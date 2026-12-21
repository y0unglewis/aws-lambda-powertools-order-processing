import { BatchProcessor, EventType } from "@aws-lambda-powertools/batch";
import { IdempotencyConfig } from "@aws-lambda-powertools/idempotency";
import { Logger } from "@aws-lambda-powertools/logger";
import { Metrics } from "@aws-lambda-powertools/metrics";

// Thời gian hiệu lực của bản ghi Idempotency: 24 giờ
export const IDEMPOTENCY_TTL_SECONDS = 86400;

// Namespace và service dimension dùng cho CloudWatch Metrics (EMF)
export const METRICS_NAMESPACE = "OrderProcessing";
export const METRICS_SERVICE_NAME = "order-processing";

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
        serviceName: METRICS_SERVICE_NAME
    });
}

// Khởi tạo bộ xử lý lỗi từng phần cho SQS Standard
export function createBatchProcessor(): BatchProcessor {
    return new BatchProcessor(EventType.SQS);
}

// Khởi tạo Metrics dùng chung cho CloudWatch EMF (chỉ dùng dimension service hữu hạn)
export function createMetrics(): Metrics {
    return new Metrics({
        namespace: METRICS_NAMESPACE,
        serviceName: METRICS_SERVICE_NAME
    });
}
