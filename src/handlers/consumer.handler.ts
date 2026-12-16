import type { Context, SQSEvent } from "aws-lambda";

import { DynamoDBClient } from "@aws-sdk/client-dynamodb";
import { DynamoDBDocumentClient } from "@aws-sdk/lib-dynamodb";

import { makeIdempotent } from "@aws-lambda-powertools/idempotency";
import { DynamoDBPersistenceLayer } from "@aws-lambda-powertools/idempotency/dynamodb";

import { OrderRepository } from "../repositories/order.repository";
import { OrderInput } from "../models/order";
import { isValidOrderEvent } from "../validators/order.validator";
import { validateLabRegion } from "../config/region";
import { createIdempotencyConfig } from "../config/powertools";

// Tạo Consumer để kiểm thử độc lập
export function createConsumerHandler(
    repository: Pick<OrderRepository, "save">
) {
    return async function (event: SQSEvent): Promise<void> {

        for (const record of event.Records) {

            try {
                const order: unknown = JSON.parse(record.body);

                if (!isValidOrderEvent(order)) {
                    throw new Error("Invalid order event.");
                }

                const result = await repository.save(order);

                // Kết quả có thể được trả về từ Idempotency
                console.log(
                    `Order result: ${result.orderId}, ` +
                    `processingCount: ${result.processingCount}, ` +
                    `messageId: ${record.messageId}`
                );

            } catch (error) {

                const errorType = error instanceof Error
                    ? error.name
                    : "UnknownError";

                console.error(
                    `Failed to process message: ${record.messageId}, ` +
                    `errorType: ${errorType}`
                );

                // Chưa bật Partial Batch Response
                throw error;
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

        const repository = new OrderRepository(client, tableName);

        const persistenceStore = new DynamoDBPersistenceLayer({
            tableName: idempotencyTableName
        });

        const processOrder = makeIdempotent(
            async (order: OrderInput) => {

                const result = await repository.saveOnce(order);

                console.log(
                    `Idempotent operation executed: ${order.orderId}`
                );

                return result;
            },
            {
                persistenceStore,
                config: idempotencyConfig,
                keyPrefix: "order-processing"
            }
        );

        consumerHandler = createConsumerHandler({
            save: processOrder
        });
    }

    idempotencyConfig.registerLambdaContext(context);

    await consumerHandler(event);
}