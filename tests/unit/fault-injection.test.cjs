const { jest: jestMock } = require("@jest/globals");
const { FullBatchFailureError } = require("@aws-lambda-powertools/batch");
const {
    IdempotencyItemAlreadyExistsError,
    IdempotencyItemNotFoundError
} = require("@aws-lambda-powertools/idempotency");
const { BasePersistenceLayer } = require("@aws-lambda-powertools/idempotency/persistence");
const { PutCommand, GetCommand } = require("@aws-sdk/lib-dynamodb");
const {
    readFaultConfig,
    injectTestFault,
    injectPostWriteFault
} = require("../../dist/config/fault-injection.js");
const { createIdempotencyConfig } = require("../../dist/config/powertools.js");
const { OrderRepository } = require("../../dist/repositories/order.repository.js");
const {
    createConsumerHandler,
    createIdempotentOrderProcessor
} = require("../../dist/handlers/consumer.handler.js");

const order = {
    orderId: "W303-20261219000000-FAULT",
    productId: "PROD-001",
    quantity: 2,
    unitPrice: 150000,
    schemaVersion: 1,
    submittedAt: "2026-12-19T00:00:00.000Z"
};

const transient = { mode: "transient", orderId: order.orderId };
const persistent = { mode: "persistent", orderId: order.orderId };

function event(receiveCount, data = order, messageId = "MSG-001") {
    return {
        Records: [{
            messageId,
            body: JSON.stringify(data),
            attributes: { ApproximateReceiveCount: receiveCount }
        }]
    };
}

function setup(config) {
    const repository = {
        save: jestMock.fn().mockResolvedValue({ processingCount: 1 })
    };
    const logger = { info: jestMock.fn(), error: jestMock.fn() };
    const handler = createConsumerHandler(repository, logger, config);
    return { repository, logger, handler };
}

describe("Giả lập lỗi và thử lại có kiểm soát", () => {
    test("Mặc định tắt, bỏ qua ID còn sót khi tắt", () => {
        expect(readFaultConfig({})).toEqual({ mode: "off" });
        expect(readFaultConfig({
            ORDER_TEST_FAULT_MODE: "off",
            ORDER_TEST_FAULT_ORDER_ID: "invalid"
        })).toEqual({ mode: "off" });
        expect(() => injectTestFault({ mode: "off" }, order.orderId, 1)).not.toThrow();
    });

    test.each(["transient", "persistent"])("Đọc cấu hình %s đúng phạm vi", mode => {
        expect(readFaultConfig({
            ORDER_TEST_FAULT_MODE: mode,
            ORDER_TEST_FAULT_ORDER_ID: order.orderId
        })).toEqual({ mode, orderId: order.orderId });
    });

    test.each([
        { ORDER_TEST_FAULT_MODE: "unknown" },
        { ORDER_TEST_FAULT_MODE: "transient" },
        { ORDER_TEST_FAULT_MODE: "persistent", ORDER_TEST_FAULT_ORDER_ID: "ORD-001" }
    ])("Từ chối cấu hình lỗi không hợp lệ", env => {
        expect(() => readFaultConfig(env)).toThrow("Invalid order test fault configuration.");
    });

    test("Lỗi tạm thời hai lượt nhận đầu, lượt thứ ba thành công", async () => {
        const { repository, logger, handler } = setup(transient);
        for (const attempt of [1, 2]) {
            await expect(handler(event(String(attempt)))).rejects.toThrow(FullBatchFailureError);
            expect(logger.error).toHaveBeenLastCalledWith("Order processing failed",
                expect.objectContaining({
                    orderId: order.orderId, messageId: "MSG-001",
                    attempt, errorType: "SimulatedTransientError", outcome: "FAILED"
                }));
        }
        expect(repository.save).not.toHaveBeenCalled();
        const result = await handler(event("3"));
        expect(result).toEqual({ batchItemFailures: [] });
        expect(repository.save).toHaveBeenCalledTimes(1);
        expect(logger.info).toHaveBeenLastCalledWith("Order processing completed",
            expect.objectContaining({ attempt: 3, processingCount: 1, outcome: "SUCCESS" }));
    });

    test.each([undefined, "0", "-1", "NaN", "1.5"])(
        "Không bỏ qua lỗi khi metadata nhận không hợp lệ: %s",
        async count => {
            const { repository, handler } = setup(transient);
            await expect(handler(event(count))).rejects.toThrow(FullBatchFailureError);
            expect(repository.save).not.toHaveBeenCalled();
        }
    );

    test("Lỗi kéo dài không ghi nghiệp vụ qua năm lần nhận mô phỏng", async () => {
        const { repository, logger, handler } = setup(persistent);
        for (let count = 1; count <= 5; count++) {
            await expect(handler(event(String(count)))).rejects.toThrow(FullBatchFailureError);
        }
        expect(repository.save).not.toHaveBeenCalled();
        expect(logger.error).toHaveBeenLastCalledWith("Order processing failed",
            expect.objectContaining({ attempt: 5, errorType: "SimulatedPersistentError" }));
    });

    test("Bản ghi ngoài phạm vi ID thử nghiệm không bị ảnh hưởng", async () => {
        const { repository, handler } = setup(persistent);
        const result = await handler(event("1", { ...order, orderId: "ORD-001" }));
        expect(result).toEqual({ batchItemFailures: [] });
        expect(repository.save).toHaveBeenCalledTimes(1);
    });

    test("Batch hỗn hợp với persistent fault chỉ trả về messageId của bản ghi lỗi", async () => {
        const { repository, handler } = setup(persistent);
        const result = await handler({
            Records: [
                {
                    messageId: "MSG-VALID-1",
                    body: JSON.stringify({ ...order, orderId: "W305-20261220010000-OK1" }),
                    attributes: { ApproximateReceiveCount: "1" }
                },
                {
                    messageId: "MSG-FAULT",
                    body: JSON.stringify(order),
                    attributes: { ApproximateReceiveCount: "1" }
                },
                {
                    messageId: "MSG-VALID-2",
                    body: JSON.stringify({ ...order, orderId: "W305-20261220010000-OK2" }),
                    attributes: { ApproximateReceiveCount: "1" }
                }
            ]
        });
        expect(result).toEqual({
            batchItemFailures: [{ itemIdentifier: "MSG-FAULT" }]
        });
        expect(repository.save).toHaveBeenCalledTimes(2);
    });

    test("Không cho client bật lỗi bằng thuộc tính trong body", async () => {
        const { repository, handler } = setup({ mode: "off" });
        await expect(handler(event("1", { ...order, faultMode: "persistent" })))
            .rejects.toThrow(FullBatchFailureError);
        expect(repository.save).not.toHaveBeenCalled();
    });

    test("readFaultConfig chấp nhận post_write_crash đúng phạm vi và injectPostWriteFault chỉ lỗi ở lần nhận 1", () => {
        const postWrite = { mode: "post_write_crash", orderId: order.orderId };
        expect(readFaultConfig({
            ORDER_TEST_FAULT_MODE: "post_write_crash",
            ORDER_TEST_FAULT_ORDER_ID: order.orderId
        })).toEqual(postWrite);
        expect(() => readFaultConfig({
            ORDER_TEST_FAULT_MODE: "post_write_crash",
            ORDER_TEST_FAULT_ORDER_ID: "ORD-INVALID"
        })).toThrow("Invalid order test fault configuration.");

        // Không ném lỗi trước khi ghi đối với chế độ post_write_crash.
        expect(() => injectTestFault(postWrite, order.orderId, 1)).not.toThrow();
        // Sau ghi: ném SimulatedPostWriteCrashError đúng ở lần nhận 1.
        expect(() => injectPostWriteFault(postWrite, order.orderId, 1))
            .toThrow("Controlled post-write crash test fault.");
        // Metadata lần nhận không hợp lệ phải ném InvalidFaultMetadataError riêng, không giả lập TC08.
        for (const badCount of [null, 0, -1, 1.5]) {
            expect(() => injectPostWriteFault(postWrite, order.orderId, badCount))
                .toThrow("Invalid receive count metadata for controlled fault injection.");
        }
        // Lần nhận >= 2, orderId khác hoặc mode off đều không ném lỗi.
        expect(() => injectPostWriteFault(postWrite, order.orderId, 2)).not.toThrow();
        expect(() => injectPostWriteFault(postWrite, "ORD-001", 1)).not.toThrow();
        expect(() => injectPostWriteFault({ mode: "off" }, order.orderId, 1)).not.toThrow();
    });

    test("TC08: Consumer ghi nhận riêng InvalidFaultMetadataError khi ApproximateReceiveCount không hợp lệ", async () => {
        const postWrite = { mode: "post_write_crash", orderId: order.orderId };
        const ordersTable = new Map();
        const mockDdb = {
            send: jestMock.fn(async command => {
                if (command instanceof PutCommand) {
                    ordersTable.set(command.input.Item.orderId, { ...command.input.Item });
                    return {};
                }
                return {};
            })
        };
        class EmptyPersistence extends BasePersistenceLayer {
            constructor() {
                super();
                this.records = new Map();
            }
            async _getRecord() {
                throw new IdempotencyItemNotFoundError("Not found");
            }
            async _putRecord(record) {
                this.records.set(record.idempotencyKey, record);
            }
            async _updateRecord(record) {
                this.records.set(record.idempotencyKey, record);
            }
            async _deleteRecord(record) {
                this.records.delete(record.idempotencyKey);
            }
        }
        const logger = { info: jestMock.fn(), error: jestMock.fn() };
        const idempotencyConfig = createIdempotencyConfig();
        idempotencyConfig.registerLambdaContext({ awsRequestId: "req-bad-meta", getRemainingTimeInMillis: () => 9000 });
        const processor = createIdempotentOrderProcessor(
            new OrderRepository(mockDdb, "orders-test"),
            new EmptyPersistence(),
            idempotencyConfig,
            logger,
            postWrite
        );
        const handler = createConsumerHandler(processor, logger, postWrite);
        await expect(handler(event("0", order, "MSG-BAD-META"), { awsRequestId: "req-bad-meta" }))
            .rejects.toThrow(FullBatchFailureError);
        expect(logger.error).toHaveBeenCalledWith(
            "Order processing failed",
            expect.objectContaining({
                orderId: order.orderId,
                messageId: "MSG-BAD-META",
                errorType: "InvalidFaultMetadataError",
                outcome: "FAILED"
            })
        );
    });

    test("TC08: lỗi có kiểm soát sau khi ghi Orders thành công không lặp side effect khi retry và từ chối conflict", async () => {
        const ordersTable = new Map();
        const mockDdb = {
            send: jestMock.fn(async command => {
                if (command instanceof PutCommand) {
                    const item = command.input.Item;
                    if (command.input.ConditionExpression === "attribute_not_exists(orderId)"
                        && ordersTable.has(item.orderId)) {
                        const err = new Error("Conditional check failed");
                        err.name = "ConditionalCheckFailedException";
                        throw err;
                    }
                    ordersTable.set(item.orderId, { ...item });
                    return {};
                }
                if (command instanceof GetCommand) {
                    const item = ordersTable.get(command.input.Key.orderId);
                    return item ? { Item: { ...item } } : {};
                }
                throw new Error("Unexpected DynamoDB command");
            })
        };

        class InMemoryPersistence extends BasePersistenceLayer {
            constructor() {
                super();
                this.records = new Map();
            }
            async _getRecord(key) {
                if (!this.records.has(key)) {
                    throw new IdempotencyItemNotFoundError("Not found");
                }
                return this.records.get(key);
            }
            async _putRecord(record) {
                if (this.records.has(record.idempotencyKey)) {
                    throw new IdempotencyItemAlreadyExistsError(
                        "Exists",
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

        const metrics = {
            stored: [],
            addMetric(name, unit, value) {
                this.stored.push({ name, unit, value });
            },
            hasStoredMetrics() {
                return this.stored.length > 0;
            },
            publishStoredMetrics: jestMock.fn(function () {
                this.stored = [];
            }),
            clearMetrics: jestMock.fn(function () {
                this.stored = [];
            })
        };
        const recordedMetrics = [];
        metrics.addMetric = jestMock.fn((name, unit, value) => {
            recordedMetrics.push({ name, unit, value });
            metrics.stored.push({ name, unit, value });
        });

        const persistence = new InMemoryPersistence();
        const logger = { info: jestMock.fn(), error: jestMock.fn() };
        const faultConfig = { mode: "post_write_crash", orderId: order.orderId };
        const repository = new OrderRepository(mockDdb, "orders-test");
        const processor = createIdempotentOrderProcessor(
            repository,
            persistence,
            createIdempotencyConfig(),
            logger,
            faultConfig
        );
        const handler = createConsumerHandler(processor, logger, faultConfig, { metrics });

        // Lần nhận 1: PutCommand ghi Orders thành công TRƯỚC khi lỗi SimulatedPostWriteCrashError xảy ra.
        await expect(handler(event("1", order, "MSG-TC08-1"), { awsRequestId: "req-tc08-1" }))
            .rejects.toThrow(FullBatchFailureError);
        expect(ordersTable.has(order.orderId)).toBe(true);
        const savedAfterCrash = ordersTable.get(order.orderId);
        expect(savedAfterCrash.processingCount).toBe(1);
        const originalFingerprint = savedAfterCrash.payloadFingerprint;
        expect(typeof originalFingerprint).toBe("string");
        // Powertools xóa lock INPROGRESS khi callback ném lỗi -> chưa có bản ghi COMPLETED.
        const completedAfterCrash = [...persistence.records.values()]
            .filter(item => item.status === "COMPLETED");
        expect(completedAfterCrash).toHaveLength(0);
        expect(logger.info).toHaveBeenCalledWith(
            "Idempotent operation executed",
            expect.objectContaining({
                orderId: order.orderId,
                attempt: 1,
                created: true,
                processingCount: 1,
                outcome: "EXECUTED"
            })
        );
        expect(logger.error).toHaveBeenCalledWith(
            "Order processing failed",
            expect.objectContaining({
                orderId: order.orderId,
                attempt: 1,
                errorType: "SimulatedPostWriteCrashError",
                outcome: "FAILED"
            })
        );

        // Conflict ngay sau crash (khi chưa có COMPLETED idempotency record): conditional write + fingerprint bảo vệ Orders.
        const conflictingOrder = { ...order, quantity: 3 };
        await expect(handler(event("2", conflictingOrder, "MSG-TC08-CONFLICT-PRE"), { awsRequestId: "req-tc08-c1" }))
            .rejects.toThrow(FullBatchFailureError);
        expect(logger.error).toHaveBeenLastCalledWith(
            "Order processing failed",
            expect.objectContaining({
                orderId: order.orderId,
                errorType: "OrderPayloadConflictError",
                outcome: "FAILED"
            })
        );
        expect(ordersTable.get(order.orderId).processingCount).toBe(1);
        expect(ordersTable.get(order.orderId).payloadFingerprint).toBe(originalFingerprint);

        // Lần nhận 2 (retry cùng payload): đi qua conditional-write fallback, không ghi mới lần nữa.
        recordedMetrics.length = 0;
        const retryResult = await handler(event("2", order, "MSG-TC08-1"), { awsRequestId: "req-tc08-2" });
        expect(retryResult).toEqual({ batchItemFailures: [] });
        expect(ordersTable.get(order.orderId).processingCount).toBe(1);
        expect(ordersTable.get(order.orderId).payloadFingerprint).toBe(originalFingerprint);
        expect(logger.info).toHaveBeenLastCalledWith(
            "Order processing completed",
            expect.objectContaining({
                orderId: order.orderId,
                attempt: 2,
                created: false,
                processingCount: 1,
                outcome: "SUCCESS"
            })
        );
        expect(recordedMetrics.some(m => m.name === "DuplicateOrders" && m.value === 1)).toBe(true);
        expect(recordedMetrics.some(m => m.name === "OrdersProcessed")).toBe(false);
        const completedAfterRetry = [...persistence.records.values()]
            .filter(item => item.status === "COMPLETED");
        expect(completedAfterRetry).toHaveLength(1);

        // Conflict sau khi đã COMPLETED: IdempotencyValidationError, không ghi đè Orders.
        await expect(handler(event("3", conflictingOrder, "MSG-TC08-CONFLICT-POST"), { awsRequestId: "req-tc08-c2" }))
            .rejects.toThrow(FullBatchFailureError);
        expect(logger.error).toHaveBeenLastCalledWith(
            "Order processing failed",
            expect.objectContaining({
                orderId: order.orderId,
                errorType: "IdempotencyValidationError",
                outcome: "FAILED"
            })
        );
        expect(ordersTable.get(order.orderId).processingCount).toBe(1);
        expect(ordersTable.get(order.orderId).payloadFingerprint).toBe(originalFingerprint);
    });
});
