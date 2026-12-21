const { beforeEach, jest: jestMock } = require("@jest/globals");
const { setTimeout: sleep } = require("node:timers/promises");
const { FullBatchFailureError } = require("@aws-lambda-powertools/batch");
const {
    IdempotencyItemAlreadyExistsError,
    IdempotencyItemNotFoundError
} = require("@aws-lambda-powertools/idempotency");
const { BasePersistenceLayer } = require("@aws-lambda-powertools/idempotency/persistence");
const { PutCommand, GetCommand } = require("@aws-sdk/lib-dynamodb");
const { createIdempotencyConfig } = require("../../dist/config/powertools.js");
const { OrderRepository } = require("../../dist/repositories/order.repository.js");
const {
    createConsumerHandler,
    createIdempotentOrderProcessor
} = require("../../dist/handlers/consumer.handler.js");

const order = {
    orderId: "W305-20261220010000-OK1",
    productId: "PROD-001",
    quantity: 2,
    unitPrice: 150000,
    schemaVersion: 1,
    submittedAt: "2026-12-20T01:00:00.000Z"
};

function createRecord(data, messageId = "MSG-001", receiveCount = "1") {
    return {
        messageId,
        body: JSON.stringify(data),
        attributes: { ApproximateReceiveCount: receiveCount }
    };
}

function createContext(awsRequestId = "req-w305-0001") {
    return {
        awsRequestId,
        getRemainingTimeInMillis: () => 9000
    };
}

describe("Kiểm tra Lambda Consumer Handler với Partial Batch Failure", () => {
    let repository;
    let logger;
    let handler;

    beforeEach(() => {
        repository = {
            save: jestMock.fn().mockImplementation(async input => ({
                orderId: input.orderId,
                processingCount: 1,
                totalAmount: input.quantity * input.unitPrice,
                status: "PROCESSED"
            }))
        };
        logger = { info: jestMock.fn(), error: jestMock.fn() };
        handler = createConsumerHandler(repository, logger);
    });

    test("All-success: xử lý thành công một record và trả batchItemFailures rỗng", async () => {
        const result = await handler(
            { Records: [createRecord(order)] },
            createContext("req-single-01")
        );

        expect(result).toEqual({ batchItemFailures: [] });
        expect(repository.save).toHaveBeenCalledTimes(1);
        expect(repository.save).toHaveBeenCalledWith(order,
            expect.objectContaining({
                orderId: order.orderId,
                messageId: "MSG-001",
                requestId: "req-single-01",
                batchSize: 1
            }));
    });

    test("All-success: xử lý thành công nhiều record trong cùng batch", async () => {
        const secondOrder = { ...order, orderId: "W305-20261220010000-OK2" };
        const result = await handler(
            { Records: [createRecord(order, "MSG-001"), createRecord(secondOrder, "MSG-002")] },
            createContext("req-multi-01")
        );

        expect(result).toEqual({ batchItemFailures: [] });
        expect(repository.save).toHaveBeenCalledTimes(2);
        expect(repository.save).toHaveBeenNthCalledWith(2, secondOrder,
            expect.objectContaining({
                orderId: secondOrder.orderId,
                messageId: "MSG-002",
                requestId: "req-multi-01",
                batchSize: 2
            }));
    });

    test("Xử lý batch rỗng trả về batchItemFailures rỗng", async () => {
        const result = await handler({ Records: [] }, createContext());

        expect(result).toEqual({ batchItemFailures: [] });
        expect(repository.save).not.toHaveBeenCalled();
    });

    test("Mixed batch: tiếp tục xử lý record hợp lệ khi record khác lỗi và trả đúng batchItemFailures", async () => {
        const secondOrder = { ...order, orderId: "W305-20261220010000-FAIL" };
        const thirdOrder = { ...order, orderId: "W305-20261220010000-OK2" };
        repository.save
            .mockResolvedValueOnce({ processingCount: 1 })
            .mockRejectedValueOnce(new Error("Write failed"))
            .mockResolvedValueOnce({ processingCount: 1 });

        const result = await handler({
            Records: [
                createRecord(order, "MSG-001"),
                createRecord(secondOrder, "MSG-002"),
                createRecord(thirdOrder, "MSG-003")
            ]
        }, createContext("req-mixed-01"));

        expect(result).toEqual({
            batchItemFailures: [{ itemIdentifier: "MSG-002" }]
        });
        expect(repository.save).toHaveBeenCalledTimes(3);
        expect(logger.info).toHaveBeenCalledTimes(2);
        expect(logger.error).toHaveBeenCalledWith("Order processing failed",
            expect.objectContaining({
                orderId: secondOrder.orderId,
                messageId: "MSG-002",
                requestId: "req-mixed-01",
                batchSize: 3,
                errorType: "ProcessingError",
                outcome: "FAILED"
            }));
    });

    test("Mixed batch với invalid payload và JSON lỗi: chỉ báo lỗi các message không hợp lệ", async () => {
        const validSecond = { ...order, orderId: "W305-20261220010000-OK2" };
        const result = await handler({
            Records: [
                { messageId: "MSG-BAD-JSON", body: "{invalid-json", attributes: { ApproximateReceiveCount: "1" } },
                createRecord(order, "MSG-OK-1"),
                createRecord({ ...order, quantity: 0 }, "MSG-BAD-QTY"),
                createRecord(validSecond, "MSG-OK-2")
            ]
        }, createContext("req-invalid-mix"));

        expect(result).toEqual({
            batchItemFailures: [
                { itemIdentifier: "MSG-BAD-JSON" },
                { itemIdentifier: "MSG-BAD-QTY" }
            ]
        });
        expect(repository.save).toHaveBeenCalledTimes(2);
        expect(logger.error).toHaveBeenCalledWith("Order processing failed",
            expect.objectContaining({
                orderId: null,
                messageId: "MSG-BAD-JSON",
                errorType: "SyntaxError",
                outcome: "FAILED",
                batchSize: 4
            }));
    });

    test("Mixed batch với bản ghi trùng lặp (duplicate) và bản ghi lỗi: giữ idempotency từng record", async () => {
        const seenOrders = new Map();
        const failingOrder = { ...order, orderId: "W305-20261220010000-FAULT" };
        const idempotentRepo = {
            save: jestMock.fn().mockImplementation(async input => {
                if (seenOrders.has(input.orderId)) {
                    return seenOrders.get(input.orderId);
                }
                const saved = { orderId: input.orderId, processingCount: 1 };
                seenOrders.set(input.orderId, saved);
                return saved;
            })
        };
        const faultHandler = createConsumerHandler(
            idempotentRepo,
            logger,
            { mode: "persistent", orderId: failingOrder.orderId }
        );

        const result = await faultHandler({
            Records: [
                createRecord(order, "MSG-DUP-1"),
                createRecord(failingOrder, "MSG-FAULT"),
                createRecord(order, "MSG-DUP-2")
            ]
        }, createContext("req-dup-mix"));

        expect(result).toEqual({
            batchItemFailures: [{ itemIdentifier: "MSG-FAULT" }]
        });
        expect(seenOrders.size).toBe(1);
        expect(seenOrders.get(order.orderId).processingCount).toBe(1);
        expect(idempotentRepo.save).toHaveBeenCalledTimes(2);
    });

    test("All-failure: một record lỗi JSON không được báo thành công giả", async () => {
        await expect(handler({
            Records: [{ messageId: "MSG-001", body: "{invalid-json" }]
        }, createContext("req-all-fail-json"))).rejects.toThrow(FullBatchFailureError);

        expect(repository.save).not.toHaveBeenCalled();
        expect(logger.error).toHaveBeenCalledWith("Order processing failed",
            expect.objectContaining({ errorType: "SyntaxError", outcome: "FAILED" }));
    });

    test("All-failure: toàn bộ batch nhiều record lỗi phải ném FullBatchFailureError", async () => {
        repository.save.mockRejectedValue(new Error("DynamoDB unavailable"));
        const records = [
            createRecord(order, "MSG-1"),
            createRecord({ ...order, orderId: "W305-20261220010000-OK2" }, "MSG-2"),
            createRecord({ ...order, orderId: "W305-20261220010000-OK3" }, "MSG-3")
        ];

        const caught = await handler({ Records: records }, createContext("req-all-fail-3"))
            .catch(err => err);

        expect(caught).toBeInstanceOf(FullBatchFailureError);
        expect(caught.recordErrors).toHaveLength(3);
        for (const err of caught.recordErrors) {
            expect(err.message).toBe("Order processing failed.");
            expect(err.cause).toBeUndefined();
        }
        expect(repository.save).toHaveBeenCalledTimes(3);
        expect(logger.error).toHaveBeenCalledTimes(3);
    });

    test("Logger có đầy đủ thông tin correlation gồm requestId và batchSize", async () => {
        const record = createRecord(order, "MSG-001", "2");
        const result = await handler({ Records: [record] }, createContext("req-corr-01"));

        expect(result).toEqual({ batchItemFailures: [] });
        expect(logger.info).toHaveBeenCalledWith("Order processing completed", {
            orderId: order.orderId,
            messageId: "MSG-001",
            runId: "W305-20261220010000",
            attempt: 2,
            requestId: "req-corr-01",
            batchSize: 1,
            processingCount: 1,
            created: true,
            outcome: "SUCCESS"
        });
    });

    test("Không ghi thông tin nhạy cảm từ lỗi gốc trong cả mixed batch và all-failure", async () => {
        const sensitiveError = new Error("PRIVATE-TEST-VALUE");
        sensitiveError.name = "IdempotencyValidationError";
        sensitiveError.existingRecord = { responseData: "PRIVATE-TEST-VALUE" };
        repository.save.mockRejectedValueOnce(sensitiveError);

        const caught = await handler({ Records: [createRecord(order, "MSG-SENSITIVE")] }, createContext())
            .catch(err => err);

        expect(caught).toBeInstanceOf(FullBatchFailureError);
        expect(JSON.stringify(caught.recordErrors)).not.toContain("PRIVATE-TEST-VALUE");
        expect(caught.recordErrors[0].cause).toBeUndefined();
        expect(logger.error).toHaveBeenCalledWith("Order processing failed",
            expect.objectContaining({
                orderId: order.orderId,
                errorType: "IdempotencyValidationError",
                outcome: "FAILED"
            }));
        const logs = JSON.stringify(logger.error.mock.calls);
        expect(logs).not.toContain("PRIVATE-TEST-VALUE");
        expect(logs).not.toContain("existingRecord");
        expect(logs).not.toContain("responseData");
    });

    test("Không sử dụng lại metadata của record trước sau khi record khác thành công hoặc lỗi", async () => {
        const result = await handler({
            Records: [
                createRecord(order, "MSG-001"),
                { messageId: "MSG-BAD", body: "{invalid-json", attributes: { ApproximateReceiveCount: "1" } },
                createRecord({ ...order, orderId: "ORD-002" }, "MSG-002")
            ]
        }, createContext("req-meta-01"));

        expect(result).toEqual({
            batchItemFailures: [{ itemIdentifier: "MSG-BAD" }]
        });
        expect(logger.error).toHaveBeenCalledWith("Order processing failed",
            expect.objectContaining({ orderId: null, messageId: "MSG-BAD", runId: null }));
        expect(logger.info).toHaveBeenNthCalledWith(2, "Order processing completed",
            expect.objectContaining({ orderId: "ORD-002", messageId: "MSG-002", runId: null }));
    });

    test("Timeout mô phỏng cục bộ: ghi nhận TimeoutError an toàn và không báo thành công giả", async () => {
        const timeoutErr = new Error("Simulated request timeout");
        timeoutErr.name = "TimeoutError";
        repository.save
            .mockResolvedValueOnce({ processingCount: 1 })
            .mockRejectedValueOnce(timeoutErr);

        const result = await handler({
            Records: [
                createRecord(order, "MSG-OK"),
                createRecord({ ...order, orderId: "W305-20261220010000-TMO" }, "MSG-TMO")
            ]
        }, createContext("req-sim-timeout"));

        expect(result).toEqual({
            batchItemFailures: [{ itemIdentifier: "MSG-TMO" }]
        });
        expect(logger.error).toHaveBeenCalledWith("Order processing failed",
            expect.objectContaining({
                orderId: "W305-20261220010000-TMO",
                messageId: "MSG-TMO",
                errorType: "TimeoutError",
                outcome: "FAILED"
            }));
    });

    test("TC05: 10 yêu cầu trùng đồng thời xử lý IdempotencyAlreadyInProgressError và chỉ ghi Orders đúng 1 lần", async () => {
        const ordersTable = new Map();
        let putCalls = 0;
        const mockDdb = {
            send: jestMock.fn(async command => {
                if (command instanceof PutCommand) {
                    await sleep(15);
                    const item = command.input.Item;
                    if (ordersTable.has(item.orderId)) {
                        const err = new Error("Conditional check failed");
                        err.name = "ConditionalCheckFailedException";
                        throw err;
                    }
                    putCalls += 1;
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

        class ConcurrentPersistence extends BasePersistenceLayer {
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

        const concurrentOrder = { ...order, orderId: "W309-20261221000000-DUP10" };
        const repo = new OrderRepository(mockDdb, "orders-test");
        const persistence = new ConcurrentPersistence();
        const sharedLogger = { info: jestMock.fn(), error: jestMock.fn() };
        const idempotencyConfig = createIdempotencyConfig();
        idempotencyConfig.registerLambdaContext(createContext("req-c-init"));
        const processor = createIdempotentOrderProcessor(
            repo,
            persistence,
            idempotencyConfig,
            sharedLogger
        );
        // Mỗi Lambda invocation đồng thời chạy trong môi trường thực thi riêng nên dùng BatchProcessor riêng,
        // nhưng dùng chung kho dữ liệu Orders và Idempotency để mô phỏng tranh chấp thật.
        const attempts = await Promise.all(
            Array.from({ length: 10 }, (_, idx) => {
                const invocationHandler = createConsumerHandler(processor, sharedLogger);
                return invocationHandler(
                    { Records: [createRecord(concurrentOrder, `MSG-C-${idx + 1}`, "1")] },
                    createContext(`req-c-${idx + 1}`)
                ).then(
                    () => ({ ok: true, idx }),
                    () => ({ ok: false, idx })
                );
            })
        );

        const succeeded = attempts.filter(entry => entry.ok);
        const failed = attempts.filter(entry => !entry.ok);
        expect(succeeded).toHaveLength(1);
        expect(failed).toHaveLength(9);
        expect(sharedLogger.error).toHaveBeenCalledWith(
            "Order processing failed",
            expect.objectContaining({
                orderId: concurrentOrder.orderId,
                errorType: "IdempotencyAlreadyInProgressError",
                outcome: "FAILED"
            })
        );

        // Retry 9 yêu cầu từng gặp IdempotencyAlreadyInProgressError.
        const retryHandler = createConsumerHandler(processor, sharedLogger);
        for (const item of failed) {
            const retryResult = await retryHandler(
                { Records: [createRecord(concurrentOrder, `MSG-C-${item.idx + 1}`, "2")] },
                createContext(`req-c-retry-${item.idx + 1}`)
            );
            expect(retryResult).toEqual({ batchItemFailures: [] });
        }

        expect(putCalls).toBe(1);
        expect(ordersTable.size).toBe(1);
        expect(ordersTable.get(concurrentOrder.orderId).processingCount).toBe(1);
        const createdLogs = sharedLogger.info.mock.calls.filter(
            ([msg, fields]) => msg === "Idempotent operation executed" && fields.created === true
        );
        expect(createdLogs).toHaveLength(1);
    });

    test.each([
        ["thiếu schemaVersion", { orderId: order.orderId, productId: "PROD-001", quantity: 2, unitPrice: 150000, submittedAt: order.submittedAt }],
        ["thiếu submittedAt", { orderId: order.orderId, productId: "PROD-001", quantity: 2, unitPrice: 150000, schemaVersion: 1 }],
        ["thiếu productId", { orderId: order.orderId, quantity: 2, unitPrice: 150000, schemaVersion: 1, submittedAt: order.submittedAt }],
        ["thiếu quantity", { orderId: order.orderId, productId: "PROD-001", unitPrice: 150000, schemaVersion: 1, submittedAt: order.submittedAt }]
    ])("TC05: từ chối dữ liệu %s và không ghi Orders", async (_, payload) => {
        await expect(handler({ Records: [createRecord(payload, "MSG-MISSING")] }, createContext("req-missing")))
            .rejects.toThrow(FullBatchFailureError);
        expect(repository.save).not.toHaveBeenCalled();
        expect(logger.error).toHaveBeenCalledWith(
            "Order processing failed",
            expect.objectContaining({
                messageId: "MSG-MISSING",
                errorType: "ProcessingError",
                outcome: "FAILED"
            })
        );
    });
});
