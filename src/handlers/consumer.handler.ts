
import type { SQSEvent } from "aws-lambda";

import { DynamoDBClient } from "@aws-sdk/client-dynamodb";
import { DynamoDBDocumentClient } from "@aws-sdk/lib-dynamodb";

import { OrderRepository } from "../repositories/order.repository";
import { isValidOrderEvent } from "../validators/order.validator";
import { validateLabRegion } from "../config/region";

// Tạo Consumer để kiểm thử độc lập
export function createConsumerHandler(
    repository: Pick<OrderRepository, "save">
) {

    return async function (event: SQSEvent): Promise<void> {

        // Xử lý lần lượt các message trong batch
        for (const record of event.Records) {

            try {
                const order: unknown = JSON.parse(record.body);

                if (!isValidOrderEvent(order)) {
                    throw new Error("Invalid order event.");
                }

                const result = await repository.save(order);

                console.log(
                    `Order processed: ${result.orderId}, ` +
                    `processingCount: ${result.processingCount}, ` +
                    `messageId: ${record.messageId}`
                );

            } catch (error) {

                console.error(
                    `Failed to process message: ${record.messageId}`
                );

                // Baseline: báo lỗi toàn bộ batch
                throw error;
            }
        }
    };
}

let repository: OrderRepository | undefined;

// Handler thực tế trên AWS
export async function handler(event: SQSEvent): Promise<void> {

    if (!repository) {

        const region = validateLabRegion(process.env.AWS_REGION);
        const tableName = process.env.ORDERS_TABLE_NAME;

        if (!tableName) {
            throw new Error("Missing ORDERS_TABLE_NAME.");
        }

        const client = DynamoDBDocumentClient.from(
            new DynamoDBClient({ region })
        );

        repository = new OrderRepository(client, tableName);
    }

    await createConsumerHandler(repository)(event);
}
