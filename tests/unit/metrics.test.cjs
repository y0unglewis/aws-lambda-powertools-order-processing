const { afterEach, beforeEach, jest: jestMock } = require("@jest/globals");
const { FullBatchFailureError } = require("@aws-lambda-powertools/batch");
const {
    IdempotencyItemAlreadyExistsError,
    IdempotencyItemNotFoundError
} = require("@aws-lambda-powertools/idempotency");
const {
    BasePersistenceLayer
} = require("@aws-lambda-powertools/idempotency/persistence");
const {
    createIdempotencyConfig,
    createMetrics
} = require("../../dist/config/powertools.js");
const {
    OrderPayloadConflictError
} = require("../../dist/repositories/order.repository.js");
const {
    METRIC_NAMES,
    createConsumerHandler,
    createIdempotentOrderProcessor
} = require("../../dist/handlers/consumer.handler.js");

const FORBIDDEN_DIMENSIONS = [
    "orderId",
    "messageId",
    "requestId",
    "runId",
    "timestamp",
    "errorMessage"
];

class InMemoryPersistenceLayer extends BasePersistenceLayer {
    constructor() {
        super();
        this.records = new Map();
    }

    async _getRecord(idempotencyKey) {
        const record = this.records.get(idempotencyKey);
        if (!record) {
            throw new IdempotencyItemNotFoundError("Record not found");
        }
        return record;
    }

    async _putRecord(record) {
        if (this.records.has(record.idempotencyKey)) {
            throw new IdempotencyItemAlreadyExistsError(
                "Record already exists",
                this.records.get(record.idempotencyKey)
            );
        }
        this.records.set(record.idempotencyKey, record);
    }

    async _updateRecord(record) {
        this.records.set(record.idempotencyKey, record);
    }

    async _deleteRecord(record) {
        this.records.delete(record.idempotencyKey);
    }
}

function makeOrder(orderId, overrides = {}) {
    return {
        orderId,
        productId: "PROD-001",
        quantity: 2,
        unitPrice: 150000,
        schemaVersion: 1,
        submittedAt: "2026-12-20T13:00:00.000Z",
        ...overrides
    };
}

function makeRecord(order, messageId = "MSG-001", receiveCount = "1") {
    return {
        messageId,
        body: JSON.stringify(order),
        attributes: { ApproximateReceiveCount: receiveCount }
    };
}

function makeContext(awsRequestId = "req-w307-001") {
    return {
        awsRequestId,
        getRemainingTimeInMillis: () => 9000
    };
}

function makeClock(stepMs = 12.5) {
    let current = 1000;
    return () => {
        const value = current;
        current += stepMs;
        return value;
    };
}

function parseEmfPayloads(spy) {
    return spy.mock.calls.map(([line]) => JSON.parse(line));
}

function getMetricValues(emf, name) {
    const raw = emf[name];
    if (raw === undefined) {
        return [];
    }
    return Array.isArray(raw) ? raw : [raw];
}

function sumMetric(emf, name) {
    return getMetricValues(emf, name).reduce((acc, value) => acc + value, 0);
}

function getMetricUnit(emf, name) {
    const defs = emf._aws.CloudWatchMetrics[0].Metrics;
    const match = defs.find(item => item.Name === name);
    return match ? match.Unit : undefined;
}

function assertValidEmfEnvelope(emf) {
    const cw = emf._aws.CloudWatchMetrics;
    expect(cw).toHaveLength(1);
    expect(cw[0].Namespace).toBe("OrderProcessing");
    expect(cw[0].Dimensions).toEqual([["service"]]);
    expect(emf.service).toBe("order-processing");

    const allDims = new Set(cw[0].Dimensions.flat());
    for (const key of FORBIDDEN_DIMENSIONS) {
        expect(allDims.has(key)).toBe(false);
        expect(Object.prototype.hasOwnProperty.call(emf, key)).toBe(false);
    }
}

describe("Kiểm tra Powertools Metrics và EMF trên Consumer", () => {
    let metrics;
    let consoleSpy;
    let logger;

    beforeEach(() => {
        metrics = createMetrics();
        consoleSpy = jestMock.spyOn(metrics.console, "log").mockImplementation(() => {});
        logger = { info: jestMock.fn(), error: jestMock.fn() };
    });

    afterEach(() => {
        metrics.clearMetrics();
        metrics.clearDimensions();
        metrics.clearMetadata();
        consoleSpy.mockRestore();
    });

    function createStack(saveOnceWithOutcome, faultConfig = { mode: "off" }, now = makeClock(10)) {
        const persistenceStore = new InMemoryPersistenceLayer();
        const config = createIdempotencyConfig();
        config.registerLambdaContext(makeContext());
        const processor = createIdempotentOrderProcessor(
            { saveOnceWithOutcome },
            persistenceStore,
            config,
            logger
        );
        const handler = createConsumerHandler(processor, logger, faultConfig, {
            metrics,
            now
        });
        return { handler, persistenceStore };
    }

    test("Đơn mới ghi nhận OrdersReceived, OrdersProcessed và ProcessingDuration (ms)", async () => {
        const order = makeOrder("W307-20261220130000-OK1");
        const saveOnceWithOutcome = jestMock.fn().mockResolvedValue({
            order: { ...order, totalAmount: 300000, status: "PROCESSED", processingCount: 1 },
            created: true
        });
        const { handler } = createStack(saveOnceWithOutcome);

        const response = await handler({ Records: [makeRecord(order, "MSG-OK1")] }, makeContext());

        expect(response).toEqual({ batchItemFailures: [] });
        const emfs = parseEmfPayloads(consoleSpy);
        expect(emfs).toHaveLength(1);
        assertValidEmfEnvelope(emfs[0]);
        expect(sumMetric(emfs[0], METRIC_NAMES.ordersReceived)).toBe(1);
        expect(sumMetric(emfs[0], METRIC_NAMES.ordersProcessed)).toBe(1);
        expect(sumMetric(emfs[0], METRIC_NAMES.duplicateOrders)).toBe(0);
        expect(sumMetric(emfs[0], METRIC_NAMES.orderErrors)).toBe(0);
        expect(sumMetric(emfs[0], METRIC_NAMES.orderRetries)).toBe(0);
        expect(sumMetric(emfs[0], METRIC_NAMES.orderConflicts)).toBe(0);
        expect(getMetricUnit(emfs[0], METRIC_NAMES.processingDuration)).toBe("Milliseconds");
        expect(getMetricValues(emfs[0], METRIC_NAMES.processingDuration)).toEqual([10]);
        expect(logger.info).toHaveBeenCalledWith(
            "Idempotent operation executed",
            expect.objectContaining({ created: true, outcome: "EXECUTED" })
        );
        expect(logger.info).toHaveBeenCalledWith(
            "Order processing completed",
            expect.objectContaining({ created: true, processingCount: 1, outcome: "SUCCESS" })
        );
    });

    test("Duplicate qua Idempotency cache hit ghi nhận DuplicateOrders, không tăng OrdersProcessed", async () => {
        const order = makeOrder("W307-20261220130000-DUP");
        const saveOnceWithOutcome = jestMock.fn().mockResolvedValue({
            order: { ...order, totalAmount: 300000, status: "PROCESSED", processingCount: 1 },
            created: true
        });
        const { handler } = createStack(saveOnceWithOutcome);

        await handler({ Records: [makeRecord(order, "MSG-1")] }, makeContext("req-1"));
        await handler({ Records: [makeRecord(order, "MSG-2")] }, makeContext("req-2"));

        expect(saveOnceWithOutcome).toHaveBeenCalledTimes(1);
        const emfs = parseEmfPayloads(consoleSpy);
        expect(emfs).toHaveLength(2);
        assertValidEmfEnvelope(emfs[0]);
        assertValidEmfEnvelope(emfs[1]);
        expect(sumMetric(emfs[0], METRIC_NAMES.ordersProcessed)).toBe(1);
        expect(sumMetric(emfs[1], METRIC_NAMES.ordersReceived)).toBe(1);
        expect(sumMetric(emfs[1], METRIC_NAMES.ordersProcessed)).toBe(0);
        expect(sumMetric(emfs[1], METRIC_NAMES.duplicateOrders)).toBe(1);
        expect(logger.info).toHaveBeenLastCalledWith(
            "Order processing completed",
            expect.objectContaining({ created: false, processingCount: 1, outcome: "SUCCESS" })
        );
    });

    test("Conditional-write fallback (cache miss nhưng DB đã có) ghi DuplicateOrders dù vẫn log EXECUTED", async () => {
        const order = makeOrder("W307-20261220130000-FB1");
        const saveOnceWithOutcome = jestMock.fn().mockResolvedValue({
            order: { ...order, totalAmount: 300000, status: "PROCESSED", processingCount: 1 },
            created: false
        });
        const { handler } = createStack(saveOnceWithOutcome);

        await handler({ Records: [makeRecord(order, "MSG-FB1")] }, makeContext());

        expect(saveOnceWithOutcome).toHaveBeenCalledTimes(1);
        const emfs = parseEmfPayloads(consoleSpy);
        expect(emfs).toHaveLength(1);
        assertValidEmfEnvelope(emfs[0]);
        expect(sumMetric(emfs[0], METRIC_NAMES.ordersReceived)).toBe(1);
        expect(sumMetric(emfs[0], METRIC_NAMES.ordersProcessed)).toBe(0);
        expect(sumMetric(emfs[0], METRIC_NAMES.duplicateOrders)).toBe(1);
        expect(logger.info).toHaveBeenCalledWith(
            "Idempotent operation executed",
            expect.objectContaining({ created: false, processingCount: 1, outcome: "EXECUTED" })
        );
    });

    test("Payload conflict từ Powertools Idempotency và từ Repository đều ghi OrderErrors và OrderConflicts", async () => {
        const order = makeOrder("W307-20261220130000-CF1");
        const saveOnceWithOutcome = jestMock.fn().mockResolvedValue({
            order: { ...order, totalAmount: 300000, status: "PROCESSED", processingCount: 1 },
            created: true
        });
        const { handler } = createStack(saveOnceWithOutcome);

        await handler({ Records: [makeRecord(order, "MSG-CF-ORIG")] }, makeContext("req-orig"));
        await expect(
            handler(
                { Records: [makeRecord({ ...order, quantity: 5 }, "MSG-CF-IDEM")] },
                makeContext("req-idem-conflict")
            )
        ).rejects.toThrow(FullBatchFailureError);

        const repoConflict = jestMock.fn().mockRejectedValue(new OrderPayloadConflictError());
        const stack2 = createStack(repoConflict);
        await expect(
            stack2.handler(
                { Records: [makeRecord(makeOrder("W307-20261220130000-CF2"), "MSG-CF-REPO")] },
                makeContext("req-repo-conflict")
            )
        ).rejects.toThrow(FullBatchFailureError);

        const emfs = parseEmfPayloads(consoleSpy);
        expect(emfs).toHaveLength(3);
        for (const emf of emfs) {
            assertValidEmfEnvelope(emf);
        }
        expect(sumMetric(emfs[1], METRIC_NAMES.orderErrors)).toBe(1);
        expect(sumMetric(emfs[1], METRIC_NAMES.orderConflicts)).toBe(1);
        expect(sumMetric(emfs[2], METRIC_NAMES.orderErrors)).toBe(1);
        expect(sumMetric(emfs[2], METRIC_NAMES.orderConflicts)).toBe(1);
        expect(logger.error).toHaveBeenLastCalledWith(
            "Order processing failed",
            expect.objectContaining({ errorType: "OrderPayloadConflictError", outcome: "FAILED" })
        );
    });

    test("Transient error và retry tăng OrderRetries khi receiveCount > 1", async () => {
        const order = makeOrder("W307-20261220130000-FAULT");
        const saveOnceWithOutcome = jestMock.fn().mockResolvedValue({
            order: { ...order, totalAmount: 300000, status: "PROCESSED", processingCount: 1 },
            created: true
        });
        const { handler } = createStack(saveOnceWithOutcome, {
            mode: "transient",
            orderId: order.orderId
        });

        await expect(handler({ Records: [makeRecord(order, "MSG-F", "1")] }, makeContext("r1")))
            .rejects.toThrow(FullBatchFailureError);
        await expect(handler({ Records: [makeRecord(order, "MSG-F", "2")] }, makeContext("r2")))
            .rejects.toThrow(FullBatchFailureError);
        await handler({ Records: [makeRecord(order, "MSG-F", "3")] }, makeContext("r3"));

        const emfs = parseEmfPayloads(consoleSpy);
        expect(emfs).toHaveLength(3);
        for (const emf of emfs) {
            assertValidEmfEnvelope(emf);
        }
        expect(sumMetric(emfs[0], METRIC_NAMES.ordersReceived)).toBe(1);
        expect(sumMetric(emfs[0], METRIC_NAMES.orderErrors)).toBe(1);
        expect(sumMetric(emfs[0], METRIC_NAMES.orderRetries)).toBe(0);

        expect(sumMetric(emfs[1], METRIC_NAMES.ordersReceived)).toBe(1);
        expect(sumMetric(emfs[1], METRIC_NAMES.orderErrors)).toBe(1);
        expect(sumMetric(emfs[1], METRIC_NAMES.orderRetries)).toBe(1);

        expect(sumMetric(emfs[2], METRIC_NAMES.ordersReceived)).toBe(1);
        expect(sumMetric(emfs[2], METRIC_NAMES.ordersProcessed)).toBe(1);
        expect(sumMetric(emfs[2], METRIC_NAMES.orderErrors)).toBe(0);
        expect(sumMetric(emfs[2], METRIC_NAMES.orderRetries)).toBe(1);
    });

    test("Partial batch failure trả đúng item lỗi và cộng gộp đúng counts trong một EMF", async () => {
        const okOrder = makeOrder("W307-20261220130000-OK1");
        const faultOrder = makeOrder("W307-20261220130000-FAULT");
        const saveOnceWithOutcome = jestMock.fn().mockResolvedValue({
            order: { ...okOrder, totalAmount: 300000, status: "PROCESSED", processingCount: 1 },
            created: true
        });
        const { handler } = createStack(saveOnceWithOutcome, {
            mode: "persistent",
            orderId: faultOrder.orderId
        });

        const response = await handler({
            Records: [
                makeRecord(okOrder, "MSG-OK1", "1"),
                makeRecord(faultOrder, "MSG-FAULT", "1"),
                makeRecord(okOrder, "MSG-DUP", "1")
            ]
        }, makeContext("req-mixed"));

        expect(response).toEqual({
            batchItemFailures: [{ itemIdentifier: "MSG-FAULT" }]
        });
        const emfs = parseEmfPayloads(consoleSpy);
        expect(emfs).toHaveLength(1);
        assertValidEmfEnvelope(emfs[0]);
        expect(sumMetric(emfs[0], METRIC_NAMES.ordersReceived)).toBe(3);
        expect(sumMetric(emfs[0], METRIC_NAMES.ordersProcessed)).toBe(1);
        expect(sumMetric(emfs[0], METRIC_NAMES.duplicateOrders)).toBe(1);
        expect(sumMetric(emfs[0], METRIC_NAMES.orderErrors)).toBe(1);
        expect(sumMetric(emfs[0], METRIC_NAMES.orderRetries)).toBe(0);
        expect(sumMetric(emfs[0], METRIC_NAMES.orderConflicts)).toBe(0);
        expect(getMetricValues(emfs[0], METRIC_NAMES.processingDuration)).toEqual([10, 10, 10]);
    });

    test("Full batch failure vẫn flush metrics và lỗi instrumentation không nuốt lỗi nghiệp vụ", async () => {
        const repoFail = {
            save: jestMock.fn().mockRejectedValue(new Error("DynamoDB unavailable"))
        };
        const handler = createConsumerHandler(repoFail, logger, { mode: "off" }, {
            metrics,
            now: makeClock(25)
        });

        await expect(handler({
            Records: [
                makeRecord(makeOrder("W307-20261220130000-E1"), "MSG-E1"),
                makeRecord(makeOrder("W307-20261220130000-E2"), "MSG-E2")
            ]
        }, makeContext("req-full-fail"))).rejects.toThrow(FullBatchFailureError);

        const emfs = parseEmfPayloads(consoleSpy);
        expect(emfs).toHaveLength(1);
        assertValidEmfEnvelope(emfs[0]);
        expect(sumMetric(emfs[0], METRIC_NAMES.ordersReceived)).toBe(2);
        expect(sumMetric(emfs[0], METRIC_NAMES.orderErrors)).toBe(2);
        expect(getMetricValues(emfs[0], METRIC_NAMES.processingDuration)).toEqual([25, 25]);

        const brokenMetrics = {
            addMetric: jestMock.fn(() => { throw new Error("Metrics failed"); }),
            hasStoredMetrics: jestMock.fn(() => true),
            publishStoredMetrics: jestMock.fn(() => { throw new Error("Flush failed"); }),
            clearMetrics: jestMock.fn()
        };
        const resilientHandler = createConsumerHandler(repoFail, logger, { mode: "off" }, {
            metrics: brokenMetrics,
            now: makeClock(5)
        });
        await expect(resilientHandler({
            Records: [makeRecord(makeOrder("W307-20261220130000-E3"), "MSG-E3")]
        }, makeContext("req-broken-metrics"))).rejects.toThrow(FullBatchFailureError);
    });

    test("Duration luôn hữu hạn, không âm; warm invocations không cộng dồn metric cũ", async () => {
        const order1 = makeOrder("W307-20261220130000-W1");
        const order2 = makeOrder("W307-20261220130000-W2");
        const saveOnceWithOutcome = jestMock.fn().mockImplementation(async input => ({
            order: { ...input, totalAmount: 300000, status: "PROCESSED", processingCount: 1 },
            created: true
        }));
        const ticks = [0, -5, 100, 117.5];
        const { handler } = createStack(
            saveOnceWithOutcome,
            { mode: "off" },
            () => ticks.shift()
        );

        await handler({ Records: [makeRecord(order1, "MSG-W1")] }, makeContext("req-warm-1"));
        await handler({ Records: [makeRecord(order2, "MSG-W2")] }, makeContext("req-warm-2"));

        const emfs = parseEmfPayloads(consoleSpy);
        expect(emfs).toHaveLength(2);
        // Lượt đầu duration âm (-5) bị bỏ qua, không ghi giá trị không hợp lệ.
        expect(getMetricValues(emfs[0], METRIC_NAMES.processingDuration)).toEqual([]);
        expect(sumMetric(emfs[0], METRIC_NAMES.ordersReceived)).toBe(1);
        expect(sumMetric(emfs[0], METRIC_NAMES.ordersProcessed)).toBe(1);

        // Lượt sau chỉ chứa dữ liệu của invocation thứ hai (không cộng dồn từ lượt 1).
        expect(getMetricValues(emfs[1], METRIC_NAMES.processingDuration)).toEqual([17.5]);
        expect(getMetricUnit(emfs[1], METRIC_NAMES.processingDuration)).toBe("Milliseconds");
        expect(sumMetric(emfs[1], METRIC_NAMES.ordersReceived)).toBe(1);
        expect(sumMetric(emfs[1], METRIC_NAMES.ordersProcessed)).toBe(1);
        expect(sumMetric(emfs[1], METRIC_NAMES.orderErrors)).toBe(0);
    });
});
