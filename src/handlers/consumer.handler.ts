import type { Context, SQSEvent, SQSRecord } from "aws-lambda";
import type { Logger } from "@aws-lambda-powertools/logger";

import { DynamoDBClient } from "@aws-sdk/client-dynamodb";
import { DynamoDBDocumentClient } from "@aws-sdk/lib-dynamodb";

import { makeIdempotent } from "@aws-lambda-powertools/idempotency";
import { DynamoDBPersistenceLayer } from "@aws-lambda-powertools/idempotency/dynamodb";

import { OrderRepository } from "../repositories/order.repository";
import { OrderInput, ProcessedOrder } from "../models/order";
import { isValidId, isValidOrderEvent } from "../validators/order.validator";
import { validateLabRegion } from "../config/region";
import {
    FaultConfig,
    injectTestFault,
    readFaultConfig
} from "../config/fault-injection";

import {
    createIdempotencyConfig,
    createLogger
} from "../config/powertools";

type LogFields = {
    orderId: string | null;
    messageId: string | null;
    runId: string | null;
    attempt: number | null;
};

interface OrderProcessor {
    save(
        order: OrderInput,
        fields: LogFields
    ): Promise<ProcessedOrder>;
}

const logger = createLogger();

// Lấy thông tin phục vụ truy vết từng SQS record
function getLogFields(
    record: SQSRecord,
    orderId: string | null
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
            : null
    };
}

// Chỉ sử dụng tên lỗi đã xác định, không ghi lỗi gốc
function getSafeErrorType(error: unknown): string {

    const allowedTypes = [
        "SyntaxError",
        "IdempotencyValidationError",
        "IdempotencyAlreadyInProgressError",
        "IdempotencyPersistenceLayerError",
        "ConditionalCheckFailedException",
        "AccessDeniedException",
        "ProvisionedThroughputExceededException",
        "ThrottlingException",
        "SimulatedTransientError",
        "SimulatedPersistentError"
    ];

    if (
        error instanceof Error &&
        allowedTypes.includes(error.name)
    ) {
        return error.name;
    }

    return "ProcessingError";
}

// Tạo Consumer để kiểm thử độc lập
export function createConsumerHandler(
    repository: OrderProcessor,
    log: Pick<Logger, "info" | "error"> = logger,
    faultConfig: FaultConfig = { mode: "off" }
) {

    return async function (event: SQSEvent): Promise<void> {

        for (const record of event.Records) {

            let fields = getLogFields(record, null);

            try {
                const order: unknown = JSON.parse(record.body);

                if (!isValidOrderEvent(order)) {
                    throw new Error("Invalid order event.");
                }

                fields = getLogFields(record, order.orderId);

                // Để Lambda/SQS tự thử lại khi lỗi; không sleep/retry lồng.
                injectTestFault(faultConfig, order.orderId, fields.attempt);

                const result = await repository.save(
                    order,
                    fields
                );

                log.info("Order processing completed", {
                    ...fields,
                    processingCount: result.processingCount,
                    outcome: "SUCCESS"
                });

            } catch (error) {

                log.error("Order processing failed", {
                    ...fields,
                    errorType: getSafeErrorType(error),
                    outcome: "FAILED"
                });

                // Không chuyển lỗi gốc ra Lambda runtime vì
                // có thể chứa dữ liệu existingRecord.
                // eslint-disable-next-line preserve-caught-error -- Bảo vệ dữ liệu nhạy cảm trong lỗi gốc.
                throw new Error("Order processing failed.");
            }
        }
    };
}

const idempotencyConfig = createIdempotencyConfig();

let consumerHandler:
    ReturnType<typeof createConsumerHandler> | undefined;

// Handler thực tế trên AWS
export async function handler(
    event: SQSEvent,
    context: Context
): Promise<void> {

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

        const processOrder = makeIdempotent(
            async (
                order: OrderInput,
                fields: LogFields
            ) => {

                const result = await repository.saveOnce(order);

                logger.info("Idempotent operation executed", {
                    ...fields,
                    processingCount: result.processingCount,
                    outcome: "EXECUTED"
                });

                return result;
            },
            {
                persistenceStore,
                config: idempotencyConfig,
                keyPrefix: "order-processing",
                dataIndexArgument: 0
            }
        );

        consumerHandler = createConsumerHandler({
            save: processOrder
        }, logger, faultConfig);
    }

    idempotencyConfig.registerLambdaContext(context);

    await consumerHandler(event);
}