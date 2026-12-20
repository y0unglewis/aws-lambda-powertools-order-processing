import { BatchProcessor, EventType } from "@aws-lambda-powertools/batch";
import { IdempotencyConfig } from "@aws-lambda-powertools/idempotency";
import { Logger } from "@aws-lambda-powertools/logger";

// Thời gian hiệu lực của bản ghi Idempotency: 24 giờ
export const IDEMPOTENCY_TTL_SECONDS = 86400;

// Cấu hình chống xử lý trùng theo orderId
export function createIdempotencyConfig(): IdempotencyConfig {
    return new IdempotencyConfig({
        eventKeyJmesPath: "orderId",
        payloadValidationJmesPath: "[productId, quantity, unitPrice]",
        expiresAfterSeconds: IDEMPOTENCY_TTL_SECONDS,
        throwOnNoIdempotencyKey: true
    });
}

// Khởi tạo Logger dùng chung
export function createLogger(): Logger {
    return new Logger({
        serviceName: "order-processing"
    });
}

// Khởi tạo bộ xử lý lỗi từng phần cho SQS Standard
export function createBatchProcessor(): BatchProcessor {
    return new BatchProcessor(EventType.SQS);
}