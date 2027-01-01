import type {
    Context,
    SQSBatchResponse,
    SQSEvent,
    SQSRecord
} from "aws-lambda";
import type { Logger } from "@aws-lambda-powertools/logger";
import {
    BatchProcessor,
    processPartialResponse
} from "@aws-lambda-powertools/batch";
import {
    Metrics,
    MetricUnit
} from "@aws-lambda-powertools/metrics";
import type { BasePersistenceLayer } from "@aws-lambda-powertools/idempotency/persistence";
import {
    IdempotencyConfig,
    makeIdempotent
} from "@aws-lambda-powertools/idempotency";
import { DynamoDBPersistenceLayer } from "@aws-lambda-powertools/idempotency/dynamodb";

import { DynamoDBClient } from "@aws-sdk/client-dynamodb";
import { DynamoDBDocumentClient } from "@aws-sdk/lib-dynamodb";

import {
    OrderRepository,
    SaveOnceResult
} from "../repositories/order.repository";
import { OrderInput, ProcessedOrder } from "../models/order";
import { isValidId, isValidOrderEvent } from "../validators/order.validator";
import { validateLabRegion } from "../config/region";
import {
    applyPostWriteFault,
    FaultConfig,
    injectTestFault,
    PostWriteFaultHooks,
    readFaultConfig
} from "../config/fault-injection";

import {
    createBatchProcessor,
    createIdempotencyConfig,
    createLogger,
    createMetrics
} from "../config/powertools";

export const METRIC_NAMES = {
    ordersReceived: "OrdersReceived",
    ordersProcessed: "OrdersProcessed",
    duplicateOrders: "DuplicateOrders",
    orderErrors: "OrderErrors",
    orderRetries: "OrderRetries",
    orderConflicts: "OrderConflicts",
    processingDuration: "ProcessingDuration"
} as const;

type LogFields = {
    orderId: string | null;
    messageId: string | null;
    runId: string | null;
    attempt: number | null;
    requestId: string | null;
    batchSize: number;
};

export type OrderProcessResult = ProcessedOrder | SaveOnceResult;

interface OrderProcessor {
    save(
        order: OrderInput,
        fields: LogFields
    ): Promise<OrderProcessResult>;
}

interface ConditionalOrderStore {
    saveOnceWithOutcome(order: OrderInput): Promise<SaveOnceResult>;
}

type MetricsRecorder = Pick<
    Metrics,
    "addMetric" | "hasStoredMetrics" | "publishStoredMetrics" | "clearMetrics"
>;

export type ConsumerHandlerOptions = {
    processor?: BatchProcessor;
    metrics?: MetricsRecorder;
    now?: () => number;
};

const logger = createLogger();

// Lấy thông tin phục vụ truy vết từng SQS record và phiên Lambda invocation
function getLogFields(
    record: SQSRecord,
    orderId: string | null,
    requestId: string | null,
    batchSize: number
): LogFields {

    const attempt = Number(
        record.attributes?.ApproximateReceiveCount
    );

    const runId = orderId?.match(
        /^(W\d{3}-\d{14})(?:-|$)/
    )?.[1] ?? null;

    return {
        orderId,
        messageId: isValidId(record.messageId)
            ? record.messageId
            : null,
        runId,
        attempt: Number.isInteger(attempt) && attempt > 0
            ? attempt
            : null,
        requestId,
        batchSize
    };
}

// Chỉ sử dụng tên lỗi đã xác định, không ghi lỗi gốc hoặc payload
function getSafeErrorType(error: unknown): string {

    const allowedTypes = [
        "SyntaxError",
        "TimeoutError",
        "IdempotencyValidationError",
        "IdempotencyAlreadyInProgressError",
        "IdempotencyPersistenceLayerError",
        "OrderPayloadConflictError",
        "ConditionalCheckFailedException",
        "AccessDeniedException",
        "ProvisionedThroughputExceededException",
        "ThrottlingException",
        "SimulatedTransientError",
        "SimulatedPersistentError",
        "SimulatedPostWriteCrashError",
        "SimulatedTimeoutFaultNotTerminatedError",
        "InvalidFaultMetadataError"
    ];

    if (
        error instanceof Error &&
        allowedTypes.includes(error.name)
    ) {
        return error.name;
    }

    return "ProcessingError";
}

// Xác định lỗi xung đột cùng orderId nhưng khác payload nghiệp vụ
function isPayloadConflictError(error: unknown): boolean {
    if (!(error instanceof Error)) {
        return false;
    }

    return (
        error.name === "IdempotencyValidationError" ||
        error.name === "OrderPayloadConflictError"
    );
}

// Type guard phân biệt SaveOnceResult với ProcessedOrder cũ
function isSaveOnceResult(result: OrderProcessResult): result is SaveOnceResult {
    return (
        typeof result === "object" &&
        result !== null &&
        "order" in result &&
        "created" in result &&
        typeof (result as SaveOnceResult).created === "boolean"
    );
}

// Chuẩn hóa kết quả trả về, giữ tương thích các caller/mock cũ chưa có trường created
function normalizeProcessResult(result: OrderProcessResult): SaveOnceResult {
    if (isSaveOnceResult(result)) {
        return result;
    }

    return {
        order: result,
        created: true
    };
}

// Ghi metric an toàn, không làm gián đoạn hoặc thay đổi lỗi nghiệp vụ
function safeRecordMetric(
    metricsClient: MetricsRecorder,
    name: string,
    unit: (typeof MetricUnit)[keyof typeof MetricUnit],
    value: number
): void {
    try {
        metricsClient.addMetric(name, unit, value);
    } catch {
        // Bỏ qua lỗi ghi nhận metric để bảo vệ luồng nghiệp vụ.
    }
}

// Flush metric cuối mỗi invocation, không rò buffer giữa warm invocations
function safeFlushMetrics(metricsClient: MetricsRecorder): void {
    try {
        if (metricsClient.hasStoredMetrics()) {
            metricsClient.publishStoredMetrics();
        } else {
            metricsClient.clearMetrics();
        }
    } catch {
        // Không để lỗi flush metric nuốt hoặc thay đổi lỗi nghiệp vụ.
    }
}

// Bọc Powertools Idempotency từng record và phân biệt ghi mới, cache hit và conditional-write fallback
export function createIdempotentOrderProcessor(
    repository: ConditionalOrderStore,
    persistenceStore: BasePersistenceLayer,
    config: IdempotencyConfig,
    log: Pick<Logger, "info"> = logger,
    faultConfig: FaultConfig = { mode: "off" },
    postWriteHooks: PostWriteFaultHooks = {}
): OrderProcessor {

    const idempotentSave = makeIdempotent(
        async (
            order: OrderInput,
            fields: LogFields,
            markCreated: () => void
        ): Promise<ProcessedOrder> => {

            const result = await repository.saveOnceWithOutcome(order);

            if (result.created) {
                markCreated();
            }

            log.info("Idempotent operation executed", {
                ...fields,
                processingCount: result.order.processingCount,
                created: result.created,
                outcome: "EXECUTED"
            });

            // Chỉ dùng cho kiểm thử sau ghi (TC08 exception, timeout 10s, SIGKILL hard crash)
            // sau khi đã ghi Orders nhưng trước khi Powertools hoàn tất bản ghi Idempotency.
            await applyPostWriteFault(
                faultConfig,
                order.orderId,
                fields.attempt,
                postWriteHooks
            );

            return result.order;
        },
        {
            persistenceStore,
            config,
            keyPrefix: "order-processing",
            dataIndexArgument: 0
        }
    );

    return {
        async save(
            order: OrderInput,
            fields: LogFields
        ): Promise<SaveOnceResult> {
            let createdInThisAttempt = false;

            const savedOrder = await idempotentSave(
                order,
                fields,
                () => {
                    createdInThisAttempt = true;
                }
            );

            return {
                order: savedOrder,
                created: createdInThisAttempt
            };
        }
    };
}

// Tạo Consumer hỗ trợ partial batch response và Powertools Metrics để kiểm thử độc lập
export function createConsumerHandler(
    repository: OrderProcessor,
    log: Pick<Logger, "info" | "error"> = logger,
    faultConfig: FaultConfig = { mode: "off" },
    processorOrOptions?: BatchProcessor | ConsumerHandlerOptions
) {

    const options: ConsumerHandlerOptions =
        processorOrOptions instanceof BatchProcessor
            ? { processor: processorOrOptions }
            : (processorOrOptions ?? {});

    const processor = options.processor ?? createBatchProcessor();
    const metricsClient = options.metrics ?? createMetrics();
    const now = options.now ?? (() => performance.now());

    return async function (
        event: SQSEvent,
        context?: Context
    ): Promise<SQSBatchResponse> {

        const batchSize = Array.isArray(event.Records)
            ? event.Records.length
            : 0;
        const requestId = isValidId(context?.awsRequestId)
            ? context.awsRequestId
            : null;

        const recordHandler = async (record: SQSRecord): Promise<void> => {
            const startedAt = now();
            let fields = getLogFields(record, null, requestId, batchSize);

            safeRecordMetric(
                metricsClient,
                METRIC_NAMES.ordersReceived,
                MetricUnit.Count,
                1
            );

            if (fields.attempt !== null && fields.attempt > 1) {
                safeRecordMetric(
                    metricsClient,
                    METRIC_NAMES.orderRetries,
                    MetricUnit.Count,
                    1
                );
            }

            try {
                const order: unknown = JSON.parse(record.body);

                if (!isValidOrderEvent(order)) {
                    throw new Error("Invalid order event.");
                }

                fields = getLogFields(
                    record,
                    order.orderId,
                    requestId,
                    batchSize
                );

                // Để Lambda/SQS tự thử lại khi lỗi; không sleep/retry lồng.
                injectTestFault(faultConfig, order.orderId, fields.attempt);

                const rawResult = await repository.save(
                    order,
                    fields
                );
                const result = normalizeProcessResult(rawResult);

                if (result.created) {
                    safeRecordMetric(
                        metricsClient,
                        METRIC_NAMES.ordersProcessed,
                        MetricUnit.Count,
                        1
                    );
                } else {
                    safeRecordMetric(
                        metricsClient,
                        METRIC_NAMES.duplicateOrders,
                        MetricUnit.Count,
                        1
                    );
                }

                log.info("Order processing completed", {
                    ...fields,
                    processingCount: result.order.processingCount,
                    created: result.created,
                    outcome: "SUCCESS"
                });

            } catch (error) {

                safeRecordMetric(
                    metricsClient,
                    METRIC_NAMES.orderErrors,
                    MetricUnit.Count,
                    1
                );

                if (isPayloadConflictError(error)) {
                    safeRecordMetric(
                        metricsClient,
                        METRIC_NAMES.orderConflicts,
                        MetricUnit.Count,
                        1
                    );
                }

                log.error("Order processing failed", {
                    ...fields,
                    errorType: getSafeErrorType(error),
                    outcome: "FAILED"
                });

                // Không chuyển lỗi gốc ra Powertools Batch hoặc Lambda runtime
                // vì có thể chứa dữ liệu existingRecord hoặc payload.
                // eslint-disable-next-line preserve-caught-error -- Bảo vệ dữ liệu nhạy cảm trong lỗi gốc.
                throw new Error("Order processing failed.");

            } finally {
                const durationMs = now() - startedAt;

                if (Number.isFinite(durationMs) && durationMs >= 0) {
                    safeRecordMetric(
                        metricsClient,
                        METRIC_NAMES.processingDuration,
                        MetricUnit.Milliseconds,
                        durationMs
                    );
                }
            }
        };

        // Xử lý tuần tự từng record để tránh tranh chấp Idempotency nội batch
        // khi SQS Standard giao trùng orderId; giữ throwOnFullBatchFailure=true
        // để toàn batch lỗi không bị báo thành công giả và luôn flush metrics.
        try {
            return await processPartialResponse(event, recordHandler, processor, {
                context,
                processInParallel: false,
                throwOnFullBatchFailure: true
            });
        } finally {
            safeFlushMetrics(metricsClient);
        }
    };
}

const idempotencyConfig = createIdempotencyConfig();
const batchProcessor = createBatchProcessor();
const metrics = createMetrics();

let consumerHandler:
    ReturnType<typeof createConsumerHandler> | undefined;

// Handler thực tế trên AWS
export async function handler(
    event: SQSEvent,
    context: Context
): Promise<SQSBatchResponse> {

    if (!consumerHandler) {

        const region = validateLabRegion(process.env.AWS_REGION);
        const faultConfig = readFaultConfig(process.env);

        const tableName = process.env.ORDERS_TABLE_NAME;
        const idempotencyTableName =
            process.env.IDEMPOTENCY_TABLE_NAME;

        if (!tableName) {
            throw new Error("Missing ORDERS_TABLE_NAME.");
        }

        if (!idempotencyTableName) {
            throw new Error("Missing IDEMPOTENCY_TABLE_NAME.");
        }

        const client = DynamoDBDocumentClient.from(
            new DynamoDBClient({ region })
        );

        const repository = new OrderRepository(
            client,
            tableName
        );

        const persistenceStore = new DynamoDBPersistenceLayer({
            tableName: idempotencyTableName
        });

        const orderProcessor = createIdempotentOrderProcessor(
            repository,
            persistenceStore,
            idempotencyConfig,
            logger,
            faultConfig
        );

        consumerHandler = createConsumerHandler(
            orderProcessor,
            logger,
            faultConfig,
            {
                processor: batchProcessor,
                metrics
            }
        );
    }

    idempotencyConfig.registerLambdaContext(context);

    return consumerHandler(event, context);
}
