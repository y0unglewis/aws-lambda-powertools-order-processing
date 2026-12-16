const { beforeEach, jest: jestMock } = require("@jest/globals");
const { createConsumerHandler } = require("../../dist/handlers/consumer.handler.js");

const order = {
    orderId: "W211-20261216020000-DUP",
    productId: "PROD-001",
    quantity: 2,
    unitPrice: 150000,
    schemaVersion: 1,
    submittedAt: "2026-12-16T02:00:00.000Z"
};

function createRecord(data, messageId = "MSG-001") {
    return {
        messageId,
        body: JSON.stringify(data),
        attributes: { ApproximateReceiveCount: "1" }
    };
}

describe("Kiểm tra Lambda Consumer Handler", () => {
    let repository;
    let logger;
    let handler;

    beforeEach(() => {
        repository = {
            save: jestMock.fn().mockResolvedValue({
                orderId: order.orderId,
                processingCount: 1,
                totalAmount: 300000,
                status: "PROCESSED"
            })
        };
        logger = { info: jestMock.fn(), error: jestMock.fn() };
        handler = createConsumerHandler(repository, logger);
    });

    test("Xử lý thành công một record", async () => {
        await handler({ Records: [createRecord(order)] });
        expect(repository.save).toHaveBeenCalledTimes(1);
        expect(repository.save).toHaveBeenCalledWith(order,
            expect.objectContaining({ orderId: order.orderId, messageId: "MSG-001" }));
    });

    test("Xử lý thành công nhiều record", async () => {
        const secondOrder = { ...order, orderId: "ORD-002" };
        await handler({ Records: [createRecord(order), createRecord(secondOrder, "MSG-002")] });
        expect(repository.save).toHaveBeenCalledTimes(2);
        expect(repository.save).toHaveBeenNthCalledWith(2, secondOrder,
            expect.objectContaining({ orderId: "ORD-002", messageId: "MSG-002" }));
    });

    test("Xử lý batch rỗng", async () => {
        await handler({ Records: [] });
        expect(repository.save).not.toHaveBeenCalled();
    });

    test("Báo lỗi khi JSON sai cú pháp", async () => {
        await expect(handler({ Records: [{ messageId: "MSG-001", body: "{invalid-json" }] }))
            .rejects.toThrow("Order processing failed.");
        expect(repository.save).not.toHaveBeenCalled();
        expect(logger.error).toHaveBeenCalledWith("Order processing failed",
            expect.objectContaining({ errorType: "SyntaxError", outcome: "FAILED" }));
    });

    test("Báo lỗi khi OrderEvent không hợp lệ", async () => {
        await expect(handler({ Records: [createRecord({ ...order, quantity: 0 })] }))
            .rejects.toThrow("Order processing failed.");
        expect(repository.save).not.toHaveBeenCalled();
    });

    test("Báo lỗi khi DynamoDB ghi thất bại", async () => {
        repository.save.mockRejectedValue(new Error("DynamoDB unavailable"));
        await expect(handler({ Records: [createRecord(order)] }))
            .rejects.toThrow("Order processing failed.");
        expect(logger.error).toHaveBeenCalled();
    });

    test("Dừng batch khi một record gặp lỗi", async () => {
        repository.save.mockResolvedValueOnce({ processingCount: 1 })
            .mockRejectedValueOnce(new Error("Write failed"));
        await expect(handler({ Records: [
            createRecord(order),
            createRecord({ ...order, orderId: "ORD-002" }, "MSG-002"),
            createRecord({ ...order, orderId: "ORD-003" }, "MSG-003")
        ] })).rejects.toThrow("Order processing failed.");
        expect(repository.save).toHaveBeenCalledTimes(2);
    });

    test("Logger có đầy đủ thông tin correlation", async () => {
        const record = createRecord(order);
        record.attributes.ApproximateReceiveCount = "2";
        await handler({ Records: [record] });
        expect(logger.info).toHaveBeenCalledWith("Order processing completed", {
            orderId: order.orderId,
            messageId: "MSG-001",
            runId: "W211-20261216020000",
            attempt: 2,
            processingCount: 1,
            outcome: "SUCCESS"
        });
    });

    test("Không ghi thông tin nhạy cảm từ lỗi gốc", async () => {
        const error = new Error("PRIVATE-TEST-VALUE");
        error.name = "IdempotencyValidationError";
        error.existingRecord = { responseData: "PRIVATE-TEST-VALUE" };
        repository.save.mockRejectedValue(error);

        const failure = handler({ Records: [createRecord(order)] });
        await expect(failure).rejects.toThrow("Order processing failed.");
        await expect(failure.catch(err => err.cause)).resolves.toBeUndefined();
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

    test("Không sử dụng lại metadata của record trước", async () => {
        await handler({ Records: [createRecord(order),
            createRecord({ ...order, orderId: "ORD-002" }, "MSG-002")] });
        expect(logger.info).toHaveBeenNthCalledWith(2, "Order processing completed",
            expect.objectContaining({ orderId: "ORD-002", messageId: "MSG-002", runId: null }));
    });
});
