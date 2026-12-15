
const {
    beforeEach,
    afterEach,
    jest: jestMock
} = require("@jest/globals");

const console = require("node:console");

const {
    createConsumerHandler
} = require("../../dist/handlers/consumer.handler.js");

const order = {
    orderId: "ORD-001",
    productId: "PROD-001",
    quantity: 2,
    unitPrice: 150000,
    schemaVersion: 1,
    submittedAt: "2026-12-15T09:00:00.000Z"
};

// Tạo SQS record giả lập
function createRecord(data, messageId = "MSG-001") {
    return {
        messageId,
        body: JSON.stringify(data)
    };
}

describe("Kiểm tra Lambda Consumer Handler", () => {

    let repository;
    let handler;

    beforeEach(() => {
        repository = {
            save: jestMock.fn().mockResolvedValue({
                orderId: "ORD-001",
                processingCount: 1,
                totalAmount: 300000,
                status: "PROCESSED"
            })
        };

        handler = createConsumerHandler(repository);

        jestMock.spyOn(console, "log")
            .mockImplementation(() => {});

        jestMock.spyOn(console, "error")
            .mockImplementation(() => {});
    });

    afterEach(() => {
        jestMock.restoreAllMocks();
    });

    test("Xử lý thành công một record", async () => {
        await handler({
            Records: [createRecord(order)]
        });

        expect(repository.save)
            .toHaveBeenCalledTimes(1);

        expect(repository.save)
            .toHaveBeenCalledWith(order);
    });

    test("Xử lý thành công nhiều record", async () => {
        const secondOrder = {
            ...order,
            orderId: "ORD-002"
        };

        await handler({
            Records: [
                createRecord(order, "MSG-001"),
                createRecord(secondOrder, "MSG-002")
            ]
        });

        expect(repository.save)
            .toHaveBeenCalledTimes(2);

        expect(repository.save)
            .toHaveBeenNthCalledWith(1, order);

        expect(repository.save)
            .toHaveBeenNthCalledWith(2, secondOrder);
    });

    test("Xử lý batch rỗng", async () => {
        await handler({
            Records: []
        });

        expect(repository.save)
            .not.toHaveBeenCalled();
    });

    test("Throw error khi JSON sai cú pháp", async () => {
        await expect(handler({
            Records: [{
                messageId: "MSG-001",
                body: "{invalid-json"
            }]
        })).rejects.toThrow(SyntaxError);

        expect(repository.save)
            .not.toHaveBeenCalled();
    });

    test("Throw error khi OrderEvent không hợp lệ", async () => {
        await expect(handler({
            Records: [
                createRecord({
                    ...order,
                    quantity: 0
                })
            ]
        })).rejects.toThrow("Invalid order event.");

        expect(repository.save)
            .not.toHaveBeenCalled();
    });

    test("Throw error khi DynamoDB ghi thất bại", async () => {
        repository.save.mockRejectedValue(
            new Error("DynamoDB unavailable")
        );

        await expect(handler({
            Records: [createRecord(order)]
        })).rejects.toThrow("DynamoDB unavailable");
    });

    test("Dừng xử lý batch khi một record gặp lỗi", async () => {
        repository.save
            .mockResolvedValueOnce({
                orderId: "ORD-001",
                processingCount: 1
            })
            .mockRejectedValueOnce(
                new Error("Write failed")
            );

        await expect(handler({
            Records: [
                createRecord(order, "MSG-001"),
                createRecord({
                    ...order,
                    orderId: "ORD-002"
                }, "MSG-002"),
                createRecord({
                    ...order,
                    orderId: "ORD-003"
                }, "MSG-003")
            ]
        })).rejects.toThrow("Write failed");

        expect(repository.save)
            .toHaveBeenCalledTimes(2);
    });

});
