const { Buffer } = require("node:buffer");
const console = require("node:console");

const { beforeEach, jest: jestMock } = require("@jest/globals");

const {
    createApiHandler
} = require("../../dist/handlers/api.handler.js");

const order = {
    orderId: "ORD-001",
    productId: "PROD-001",
    quantity: 2,
    unitPrice: 150000
};

const processedOrder = {
    ...order,
    totalAmount: 300000,
    status: "PROCESSED",
    processedAt: "2026-12-15T09:00:00.000Z",
    payloadFingerprint: "a".repeat(64),
    processingCount: 1
};

// Tạo event giả lập từ API Gateway
function createEvent(routeKey, data = {}) {
    return {
        routeKey,
        isBase64Encoded: false,
        ...data
    };
}

describe("Kiểm tra Lambda API Handler", () => {

    let dependencies;
    let handler;

    beforeEach(() => {
        dependencies = {
            sendOrder: jestMock.fn(),
            findOrder: jestMock.fn()
        };

        handler = createApiHandler(dependencies);
    });

    // GET /health

    test("Health check trả HTTP 200", async () => {
        const result = await handler(
            createEvent("GET /health")
        );

        expect(result.statusCode).toBe(200);
        expect(JSON.parse(result.body)).toEqual({
            status: "OK"
        });

        expect(dependencies.sendOrder).not.toHaveBeenCalled();
        expect(dependencies.findOrder).not.toHaveBeenCalled();
    });

    // POST /orders

    test("Đơn hàng hợp lệ trả HTTP 202", async () => {
        dependencies.sendOrder.mockResolvedValue("MSG-001");

        const result = await handler(
            createEvent("POST /orders", {
                body: JSON.stringify(order)
            })
        );

        expect(result.statusCode).toBe(202);

        expect(JSON.parse(result.body)).toEqual({
            orderId: "ORD-001",
            status: "ACCEPTED"
        });

        expect(dependencies.sendOrder)
            .toHaveBeenCalledWith(order);
    });

    test("Chấp nhận JSON được mã hóa Base64", async () => {
        dependencies.sendOrder.mockResolvedValue("MSG-001");

        const body = Buffer.from(
            JSON.stringify(order)
        ).toString("base64");

        const result = await handler(
            createEvent("POST /orders", {
                body,
                isBase64Encoded: true
            })
        );

        expect(result.statusCode).toBe(202);
        expect(dependencies.sendOrder)
            .toHaveBeenCalledWith(order);
    });

    test("JSON sai cú pháp trả HTTP 400", async () => {
        const result = await handler(
            createEvent("POST /orders", {
                body: "{invalid-json"
            })
        );

        expect(result.statusCode).toBe(400);
        expect(dependencies.sendOrder).not.toHaveBeenCalled();
    });

    test("Thiếu request body trả HTTP 400", async () => {
        const result = await handler(
            createEvent("POST /orders")
        );

        expect(result.statusCode).toBe(400);
        expect(dependencies.sendOrder).not.toHaveBeenCalled();
    });

    test("Đơn hàng không hợp lệ trả HTTP 400", async () => {
        const result = await handler(
            createEvent("POST /orders", {
                body: JSON.stringify({
                    ...order,
                    quantity: 0
                })
            })
        );

        expect(result.statusCode).toBe(400);
        expect(dependencies.sendOrder).not.toHaveBeenCalled();
    });

    test("Lỗi gửi SQS trả HTTP 503", async () => {
        jestMock.spyOn(console, "error")
            .mockImplementation(() => {});

        dependencies.sendOrder.mockRejectedValue(
            new Error("SQS unavailable")
        );

        const result = await handler(
            createEvent("POST /orders", {
                body: JSON.stringify(order)
            })
        );

        expect(result.statusCode).toBe(503);
    });

    // GET /orders/{orderId}

    test("Tìm thấy đơn hàng trả HTTP 200", async () => {
        dependencies.findOrder.mockResolvedValue(
            processedOrder
        );

        const result = await handler(
            createEvent("GET /orders/{orderId}", {
                pathParameters: {
                    orderId: "ORD-001"
                }
            })
        );

        expect(result.statusCode).toBe(200);

        const body = JSON.parse(result.body);

        expect(body).toEqual({
            ...order,
            totalAmount: 300000,
            status: "PROCESSED",
            processedAt: processedOrder.processedAt
        });

        expect(body).not.toHaveProperty("processingCount");
        expect(body).not.toHaveProperty("payloadFingerprint");

        expect(dependencies.findOrder)
            .toHaveBeenCalledWith("ORD-001");
    });

    test("Không tìm thấy đơn hàng trả HTTP 404", async () => {
        dependencies.findOrder.mockResolvedValue(null);

        const result = await handler(
            createEvent("GET /orders/{orderId}", {
                pathParameters: {
                    orderId: "ORD-999"
                }
            })
        );

        expect(result.statusCode).toBe(404);
    });

    test("orderId không hợp lệ trả HTTP 400", async () => {
        for (const orderId of ["", "ORD 001", undefined]) {
            const result = await handler(
                createEvent("GET /orders/{orderId}", {
                    pathParameters: {
                        orderId
                    }
                })
            );

            expect(result.statusCode).toBe(400);
        }

        expect(dependencies.findOrder)
            .not.toHaveBeenCalled();
    });

    test("Lỗi truy vấn DynamoDB trả HTTP 503", async () => {
        jestMock.spyOn(console, "error")
            .mockImplementation(() => {});

        dependencies.findOrder.mockRejectedValue(
            new Error("DynamoDB unavailable")
        );

        const result = await handler(
            createEvent("GET /orders/{orderId}", {
                pathParameters: {
                    orderId: "ORD-001"
                }
            })
        );

        expect(result.statusCode).toBe(503);
    });

    test("Endpoint không tồn tại trả HTTP 404", async () => {
        const result = await handler(
            createEvent("GET /unknown")
        );

        expect(result.statusCode).toBe(404);
        expect(dependencies.sendOrder).not.toHaveBeenCalled();
        expect(dependencies.findOrder).not.toHaveBeenCalled();
    });

});
