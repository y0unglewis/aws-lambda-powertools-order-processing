import {
    DynamoDBDocumentClient,
    GetCommand,
    UpdateCommand,
    PutCommand
} from "@aws-sdk/lib-dynamodb";

import { OrderInput, ProcessedOrder } from "../models/order";
import { prepareOrder } from "../services/order.service";

// Lỗi xung đột khi cùng orderId nhưng nội dung nghiệp vụ khác nhau
export class OrderPayloadConflictError extends Error {
    constructor(cause?: unknown) {
        super(
            "Order payload conflict.",
            cause !== undefined ? { cause } : undefined
        );
        this.name = "OrderPayloadConflictError";
    }
}

// Kết quả ghi có điều kiện kèm trạng thái tạo mới hay đã tồn tại
export interface SaveOnceResult {
    order: ProcessedOrder;
    created: boolean;
}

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

    // Lưu đơn hàng một lần và phân biệt ghi mới với fallback do conditional write
    async saveOnceWithOutcome(order: OrderInput): Promise<SaveOnceResult> {

        const data: ProcessedOrder = {
            ...prepareOrder(order),
            processingCount: 1
        };

        try {
            await this.client.send(
                new PutCommand({
                    TableName: this.tableName,
                    Item: data,
                    ConditionExpression:
                        "attribute_not_exists(orderId)"
                })
            );

            return {
                order: data,
                created: true
            };

        } catch (error) {

            if (
                !(error instanceof Error) ||
                error.name !== "ConditionalCheckFailedException"
            ) {
                throw error;
            }

            // Đọc lại dữ liệu nếu orderId đã tồn tại
            const existing = await this.findById(order.orderId);

            if (!existing) {
                throw error;
            }

            // Không cho phép cùng ID nhưng nội dung khác
            if (
                existing.payloadFingerprint !==
                data.payloadFingerprint
            ) {
                throw new OrderPayloadConflictError(error);
            }

            // Trả kết quả cũ, không ghi nghiệp vụ lần nữa
            return {
                order: existing,
                created: false
            };
        }
    }

    // Lưu đơn hàng một lần, giữ tương thích chữ ký cũ cho các caller và unit test
    async saveOnce(order: OrderInput): Promise<ProcessedOrder> {
        const result = await this.saveOnceWithOutcome(order);
        return result.order;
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
