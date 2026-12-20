const { beforeEach, jest: jestMock } = require("@jest/globals");

const {
    createPayloadFingerprint
} = require("../../dist/services/order.service.js");

const {
    OrderPayloadConflictError,
    OrderRepository
} = require("../../dist/repositories/order.repository.js");

const {
    UpdateCommand,
    GetCommand,
    PutCommand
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

    test("Chỉ tạo đơn hàng khi orderId chưa tồn tại", async () => {

    client.send.mockResolvedValue({});

    const result = await repository.saveOnce(order);
    const command = client.send.mock.calls[0][0];

    expect(command).toBeInstanceOf(PutCommand);

    expect(command.input.ConditionExpression)
        .toBe("attribute_not_exists(orderId)");

    expect(result.processingCount).toBe(1);
    expect(result.totalAmount).toBe(300000);
});

test("Trả lại đơn hàng cũ khi gửi trùng", async () => {

    const existing = {
        ...order,
        payloadFingerprint: createPayloadFingerprint(order),
        totalAmount: 300000,
        processingCount: 1,
        status: "PROCESSED",
        processedAt: "2026-12-16T00:00:00.000Z"
    };

    const error = new Error("Order already exists");
    error.name = "ConditionalCheckFailedException";

    client.send
        .mockRejectedValueOnce(error)
        .mockResolvedValueOnce({ Item: existing });

    const result = await repository.saveOnce(order);

    expect(result).toEqual(existing);
    expect(result.processingCount).toBe(1);
    expect(client.send).toHaveBeenCalledTimes(2);

    expect(client.send.mock.calls[1][0])
        .toBeInstanceOf(GetCommand);
});

test("Từ chối đơn hàng có payload conflict", async () => {

    const error = new Error("Order already exists");
    error.name = "ConditionalCheckFailedException";

    client.send
        .mockRejectedValueOnce(error)
        .mockResolvedValueOnce({
            Item: {
                ...order,
                quantity: 3,
                payloadFingerprint: createPayloadFingerprint({
                    ...order,
                    quantity: 3
                })
            }
        });

    await expect(repository.saveOnce(order))
        .rejects.toThrow("Order payload conflict.");
    });

    test("Không bỏ qua lỗi khi không tìm thấy đơn cũ", async () => {

        const error = new Error("Conditional write failed");
        error.name = "ConditionalCheckFailedException";

        client.send
            .mockRejectedValueOnce(error)
            .mockResolvedValueOnce({});

        await expect(repository.saveOnce(order))
            .rejects.toThrow("Conditional write failed");
    });

    test("Không bỏ qua lỗi kết nối DynamoDB", async () => {

        client.send.mockRejectedValue(
            new Error("DynamoDB unavailable")
        );

        await expect(repository.saveOnce(order))
            .rejects.toThrow("DynamoDB unavailable");
    });

    test("saveOnceWithOutcome trả created=true khi ghi mới thành công", async () => {
        client.send.mockResolvedValue({});

        const result = await repository.saveOnceWithOutcome(order);

        expect(result.created).toBe(true);
        expect(result.order.orderId).toBe(order.orderId);
        expect(result.order.processingCount).toBe(1);
    });

    test("saveOnceWithOutcome trả created=false khi conditional-write fallback trùng payload", async () => {
        const existing = {
            ...order,
            payloadFingerprint: createPayloadFingerprint(order),
            totalAmount: 300000,
            processingCount: 1,
            status: "PROCESSED",
            processedAt: "2026-12-20T00:00:00.000Z"
        };
        const error = new Error("ConditionalCheckFailedException");
        error.name = "ConditionalCheckFailedException";

        client.send
            .mockRejectedValueOnce(error)
            .mockResolvedValueOnce({ Item: existing });

        const result = await repository.saveOnceWithOutcome(order);

        expect(result.created).toBe(false);
        expect(result.order).toEqual(existing);
    });

    test("saveOnceWithOutcome ném OrderPayloadConflictError khi khác payload", async () => {
        const error = new Error("Order already exists");
        error.name = "ConditionalCheckFailedException";

        client.send
            .mockRejectedValueOnce(error)
            .mockResolvedValueOnce({
                Item: {
                    ...order,
                    quantity: 4,
                    payloadFingerprint: createPayloadFingerprint({
                        ...order,
                        quantity: 4
                    })
                }
            });

        const caught = await repository.saveOnceWithOutcome(order).catch(err => err);
        expect(caught).toBeInstanceOf(OrderPayloadConflictError);
        expect(caught.name).toBe("OrderPayloadConflictError");
        expect(caught.message).toBe("Order payload conflict.");
    });
    
});
