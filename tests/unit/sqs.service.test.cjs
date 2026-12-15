
const { jest: jestMock } = require("@jest/globals");

const {
    SqsService
} = require("../../dist/services/sqs.service.js");

const {
    SendMessageCommand
} = require("@aws-sdk/client-sqs");

const order = {
    orderId: "ORD-001",
    productId: "PROD-001",
    quantity: 2,
    unitPrice: 150000
};

const queueUrl = "https://example.com/orders-test";

describe("Kiểm tra SQS Service", () => {

    test("Gửi đúng nội dung đơn hàng vào SQS", async () => {
        const client = {
            send: jestMock.fn().mockResolvedValue({
                MessageId: "MSG-001"
            })
        };

        const service = new SqsService(client, queueUrl);

        const result = await service.sendOrder(order);

        const command = client.send.mock.calls[0][0];
        const body = JSON.parse(command.input.MessageBody);

        expect(command).toBeInstanceOf(SendMessageCommand);
        expect(command.input.QueueUrl).toBe(queueUrl);

        expect(body).toEqual({
            ...order,
            schemaVersion: 1,
            submittedAt: expect.any(String)
        });

        expect(new Date(body.submittedAt).toISOString())
            .toBe(body.submittedAt);

        expect(result).toBe("MSG-001");
    });

    test("Báo lỗi nếu SQS không trả MessageId", async () => {
        const client = {
            send: jestMock.fn().mockResolvedValue({})
        };

        const service = new SqsService(client, queueUrl);

        await expect(service.sendOrder(order))
            .rejects.toThrow("SQS did not return a MessageId.");
    });

    test("Không bỏ qua lỗi khi gửi message", async () => {
        const client = {
            send: jestMock.fn().mockRejectedValue(
                new Error("SQS unavailable")
            )
        };

        const service = new SqsService(client, queueUrl);

        await expect(service.sendOrder(order))
            .rejects.toThrow("SQS unavailable");
    });

});
