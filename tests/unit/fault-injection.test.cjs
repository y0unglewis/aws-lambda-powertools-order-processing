const { jest: jestMock } = require("@jest/globals");
const { FullBatchFailureError } = require("@aws-lambda-powertools/batch");
const {
    readFaultConfig,
    injectTestFault
} = require("../../dist/config/fault-injection.js");
const { createConsumerHandler } = require("../../dist/handlers/consumer.handler.js");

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
});
