import { createHash } from "node:crypto";
import { OrderInput, ProcessedOrder } from "../models/order";

// Tính tổng tiền của đơn hàng
export function calculateTotalAmount(
    quantity: number,
    unitPrice: number
): number {
    return quantity * unitPrice;
}

// Tạo fingerprint từ nội dung đơn hàng
export function createPayloadFingerprint(
    order: OrderInput
): string {
    const payload = JSON.stringify([
        order.orderId,
        order.productId,
        order.quantity,
        order.unitPrice
    ]);

    return createHash("sha256")
        .update(payload)
        .digest("hex");
}

// Chuẩn bị dữ liệu đơn hàng trước khi lưu
export function prepareOrder(
    order: OrderInput
): Omit<ProcessedOrder, "processingCount"> {
    return {
        orderId: order.orderId,
        productId: order.productId,
        quantity: order.quantity,
        unitPrice: order.unitPrice,
        totalAmount: calculateTotalAmount(
            order.quantity,
            order.unitPrice
        ),
        payloadFingerprint: createPayloadFingerprint(order),
        status: "PROCESSED",
        processedAt: new Date().toISOString()
    };
}