
const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");

const {
    DynamoDBClient
} = require("@aws-sdk/client-dynamodb");

const {
    DynamoDBDocumentClient,
    DeleteCommand
} = require("@aws-sdk/lib-dynamodb");

const {
    OrderRepository
} = require("../../dist/repositories/order.repository.js");

async function main() {
    if (process.env.RUN_AWS_SMOKE !== "1") {
        throw new Error("AWS integration test is not enabled.");
    }

    const tableName = "lambda-powertools-baseline-orders";

    const client = DynamoDBDocumentClient.from(
        new DynamoDBClient({
            region: "us-east-1",
            maxAttempts: 1
        })
    );

    const repository = new OrderRepository(client, tableName);

    const order = {
        orderId: `W2-02-SDK-${randomUUID()}`,
        productId: "PROD-001",
        quantity: 2,
        unitPrice: 150000
    };

    console.log("Table:", tableName);
    console.log("Order ID:", order.orderId);

    assert.equal(
        await repository.findById(order.orderId),
        null
    );

    try {
        // 1. Lưu đơn hàng lần đầu
        const first = await repository.save(order);

        assert.equal(first.processingCount, 1);
        assert.equal(first.totalAmount, 300000);

        console.log("First save: PASS", first.processingCount);

        // 2. Xử lý lại đơn hàng
        const second = await repository.save(order);

        assert.equal(second.processingCount, 2);

        console.log("Duplicate save: PASS", second.processingCount);

        // 3. Thực hiện ba lần ghi đồng thời
        const results = await Promise.allSettled([
            repository.save(order),
            repository.save(order),
            repository.save(order)
        ]);

        const counts = results.map(result => {
            if (result.status === "rejected") {
                throw result.reason;
            }

            return result.value.processingCount;
        }).sort((a, b) => a - b);

        assert.deepEqual(counts, [3, 4, 5]);

        console.log("Concurrent saves: PASS", counts);

        // 4. Kiểm tra xung đột nội dung
        await assert.rejects(
            repository.save({
                ...order,
                quantity: 3
            }),
            { name: "ConditionalCheckFailedException" }
        );

        console.log("Payload conflict: PASS");

        // 5. Kiểm tra dữ liệu sau conflict
        const final = await repository.findById(order.orderId);

        assert.equal(final.processingCount, 5);
        assert.equal(final.quantity, 2);
        assert.equal(final.totalAmount, 300000);
        assert.equal(final.payloadFingerprint, first.payloadFingerprint);
        assert.equal(final.processedAt, first.processedAt);

        console.log("Final GetItem: PASS");
        console.log(JSON.stringify(final, null, 2));

    } finally {
        // Chỉ xóa đơn hàng của lần kiểm thử này
        await client.send(new DeleteCommand({
            TableName: tableName,
            Key: {
                orderId: order.orderId
            }
        }));

        assert.equal(
            await repository.findById(order.orderId),
            null
        );

        console.log("Test data cleanup: PASS");
    }

    console.log("=== ALL SDK TESTS PASSED ===");
}

main().catch(error => {
    console.error(error);
    process.exitCode = 1;
});
