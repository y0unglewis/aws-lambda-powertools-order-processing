// Dữ liệu đơn hàng nhận từ API
export interface OrderInput {
    orderId: string;
    productId: string;
    quantity: number;
    unitPrice: number;
}

// Dữ liệu đơn hàng được gửi vào SQS
export interface OrderEvent extends OrderInput {
    schemaVersion: 1;
    submittedAt: string;
}

// Dữ liệu đơn hàng sau khi xử lý
export interface ProcessedOrder extends OrderInput {
    totalAmount: number;
    payloadFingerprint: string;
    status: "PROCESSED";
    processedAt: string;
    processingCount: number;
}
