
const {
    calculateTotalAmount,
    createPayloadFingerprint,
    prepareOrder
} = require("../../dist/services/order.service.js");

const order = {
    orderId: "ORD-001",
    productId: "PROD-001",
    quantity: 2,
    unitPrice: 150000
};

describe("Kiểm tra nghiệp vụ đơn hàng", () => {

    test("Tính đúng tổng tiền", () => {
        expect(calculateTotalAmount(2, 150000))
            .toBe(300000);
    });

    test("Fingerprint giống nhau khi cùng nội dung", () => {
        expect(createPayloadFingerprint(order))
            .toBe(createPayloadFingerprint({ ...order }));
    });

    test("Fingerprint thay đổi khi nội dung thay đổi", () => {
        const changedOrder = {
            ...order,
            quantity: 3
        };

        expect(createPayloadFingerprint(order))
            .not.toBe(createPayloadFingerprint(changedOrder));
    });

    test("Fingerprint không phụ thuộc vào thời gian gửi", () => {
        const first = {
            ...order,
            submittedAt: "2026-12-15T01:00:00Z"
        };

        const second = {
            ...order,
            submittedAt: "2026-12-15T02:00:00Z"
        };

        expect(createPayloadFingerprint(first))
            .toBe(createPayloadFingerprint(second));
    });

    test("Chuẩn bị đúng dữ liệu đơn hàng", () => {
        const result = prepareOrder(order);

        expect(result.orderId).toBe("ORD-001");
        expect(result.totalAmount).toBe(300000);
        expect(result.status).toBe("PROCESSED");
        expect(result.payloadFingerprint).toHaveLength(64);
        expect(result.processedAt).toBeDefined();
        expect(result).not.toHaveProperty("processingCount");
    });

});
