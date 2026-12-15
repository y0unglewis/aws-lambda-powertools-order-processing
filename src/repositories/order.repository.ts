
import {
    DynamoDBDocumentClient,
    GetCommand,
    UpdateCommand
} from "@aws-sdk/lib-dynamodb";

import { OrderInput, ProcessedOrder } from "../models/order";
import { prepareOrder } from "../services/order.service";

export class OrderRepository {

    constructor(
        private readonly client: DynamoDBDocumentClient,
        private readonly tableName: string
    ) {}

    // Lưu đơn hàng và tăng số lần xử lý
    async save(order: OrderInput): Promise<ProcessedOrder> {
        const data = prepareOrder(order);

        const command = new UpdateCommand({
            TableName: this.tableName,

            Key: {
                orderId: data.orderId
            },

            UpdateExpression: `
                SET productId = :productId,
                    quantity = :quantity,
                    unitPrice = :unitPrice,
                    totalAmount = :totalAmount,
                    payloadFingerprint = :fingerprint,
                    #status = :status,
                    processedAt = if_not_exists(processedAt, :processedAt)
                ADD processingCount :one
            `,

            ConditionExpression:
                "attribute_not_exists(orderId) OR payloadFingerprint = :fingerprint",

            ExpressionAttributeNames: {
                "#status": "status"
            },

            ExpressionAttributeValues: {
                ":productId": data.productId,
                ":quantity": data.quantity,
                ":unitPrice": data.unitPrice,
                ":totalAmount": data.totalAmount,
                ":fingerprint": data.payloadFingerprint,
                ":status": data.status,
                ":processedAt": data.processedAt,
                ":one": 1
            },

            ReturnValues: "ALL_NEW"
        });

        const result = await this.client.send(command);

        if (!result.Attributes) {
            throw new Error("DynamoDB did not return the updated order.");
        }

        return result.Attributes as ProcessedOrder;
    }

    // Tìm đơn hàng theo orderId
    async findById(orderId: string): Promise<ProcessedOrder | null> {
        const command = new GetCommand({
            TableName: this.tableName,
            Key: {
                orderId: orderId
            },
            ConsistentRead: true
        });

        const result = await this.client.send(command);

        if (!result.Item) {
            return null;
        }

        return result.Item as ProcessedOrder;
    }
}
