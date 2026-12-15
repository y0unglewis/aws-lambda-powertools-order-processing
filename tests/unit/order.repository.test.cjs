const { beforeEach, jest: jestMock } = require("@jest/globals");

const {
    OrderRepository
} = require("../../dist/repositories/order.repository.js");

const {
    UpdateCommand,
    GetCommand
} = require("@aws-sdk/lib-dynamodb");

const order = {
    orderId: "ORD-001",
    productId: "PROD-001",
    quantity: 2,
    unitPrice: 150000
};

describe("Kiểm tra Order Repository", () => {

    let client;
    let repository;

    beforeEach(() => {
        client = {
            send: jestMock.fn()
        };

        repository = new OrderRepository(
            client,
            "orders-test"
        );
    });

    test("Lưu đơn hàng bằng Atomic Counter", async () => {
        client.send.mockResolvedValue({
            Attributes: {
                ...order,
                totalAmount: 300000,
                status: "PROCESSED",
                processingCount: 1
            }
        });

        const result = await repository.save(order);
        const command = client.send.mock.calls[0][0];

        expect(command).toBeInstanceOf(UpdateCommand);
        expect(command.input.TableName).toBe("orders-test");
        expect(command.input.Key.orderId).toBe("ORD-001");

        expect(command.input.UpdateExpression)
            .toContain("ADD processingCount :one");

        expect(command.input.ExpressionAttributeValues[":one"])
            .toBe(1);

        expect(result.processingCount).toBe(1);
    });

    test("Truy vấn đơn hàng theo orderId", async () => {
        client.send.mockResolvedValue({
            Item: order
        });

        const result = await repository.findById("ORD-001");
        const command = client.send.mock.calls[0][0];

        expect(command).toBeInstanceOf(GetCommand);
        expect(command.input.Key.orderId).toBe("ORD-001");
        expect(command.input.ConsistentRead).toBe(true);
        expect(result.orderId).toBe("ORD-001");
    });

    test("Trả về null nếu đơn hàng không tồn tại", async () => {
        client.send.mockResolvedValue({});

        const result = await repository.findById("ORD-999");

        expect(result).toBeNull();
    });

    test("Không bỏ qua lỗi từ DynamoDB", async () => {
        client.send.mockRejectedValue(
            new Error("DynamoDB unavailable")
        );

        await expect(repository.save(order))
            .rejects.toThrow("DynamoDB unavailable");
    });

    test("Từ chối cập nhật khi xảy ra payload conflict", async () => {
        const error = new Error("Payload conflict");
        error.name = "ConditionalCheckFailedException";

        client.send.mockRejectedValue(error);

        await expect(repository.save(order))
            .rejects.toThrow("Payload conflict");

        const command = client.send.mock.calls[0][0];

        expect(command.input.ConditionExpression).toBe(
            "attribute_not_exists(orderId) OR payloadFingerprint = :fingerprint"
        );
    });

});
