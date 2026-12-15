
import type {
    APIGatewayProxyEventV2,
    APIGatewayProxyStructuredResultV2
} from "aws-lambda";

import { SQSClient } from "@aws-sdk/client-sqs";
import { DynamoDBClient } from "@aws-sdk/client-dynamodb";
import { DynamoDBDocumentClient } from "@aws-sdk/lib-dynamodb";

import { OrderInput, ProcessedOrder } from "../models/order";
import { SqsService } from "../services/sqs.service";
import { OrderRepository } from "../repositories/order.repository";

import {
    isValidId,
    isValidOrderInput
} from "../validators/order.validator";

import { validateLabRegion } from "../config/region";

// Các chức năng mà API Handler cần sử dụng
interface ApiDependencies {
    sendOrder(order: OrderInput): Promise<string>;

    findOrder(
        orderId: string
    ): Promise<ProcessedOrder | null>;
}

// Tạo HTTP response
function response(
    statusCode: number,
    body: object
): APIGatewayProxyStructuredResultV2 {
    return {
        statusCode,
        headers: {
            "content-type": "application/json"
        },
        body: JSON.stringify(body)
    };
}

// Tạo Handler để có thể kiểm thử độc lập
export function createApiHandler(dependencies: ApiDependencies) {

    return async function (
        event: APIGatewayProxyEventV2
    ): Promise<APIGatewayProxyStructuredResultV2> {

        // GET /health
        if (event.routeKey === "GET /health") {
            return response(200, {
                status: "OK"
            });
        }

        // POST /orders
        if (event.routeKey === "POST /orders") {
            let input: unknown;

            try {
                const body = event.isBase64Encoded
                    ? Buffer.from(
                        event.body ?? "",
                        "base64"
                    ).toString("utf8")
                    : event.body ?? "";

                input = JSON.parse(body);
            } catch {
                return response(400, {
                    message: "Invalid JSON body."
                });
            }

            if (!isValidOrderInput(input)) {
                return response(400, {
                    message: "Invalid order input."
                });
            }

            try {
                await dependencies.sendOrder(input);

                return response(202, {
                    orderId: input.orderId,
                    status: "ACCEPTED"
                });

            } catch {
                console.error("SQS SendMessage failed.");

                return response(503, {
                    message: "Unable to confirm order submission."
                });
            }
        }

        // GET /orders/{orderId}
        if (event.routeKey === "GET /orders/{orderId}") {
            const orderId = event.pathParameters?.orderId;

            if (!isValidId(orderId)) {
                return response(400, {
                    message: "Invalid orderId."
                });
            }

            try {
                const order = await dependencies.findOrder(orderId);

                if (!order) {
                    return response(404, {
                        message: "Order not found."
                    });
                }

                return response(200, {
                    orderId: order.orderId,
                    productId: order.productId,
                    quantity: order.quantity,
                    unitPrice: order.unitPrice,
                    totalAmount: order.totalAmount,
                    status: order.status,
                    processedAt: order.processedAt
                });

            } catch {
                console.error("DynamoDB GetItem failed.");

                return response(503, {
                    message: "Unable to retrieve order."
                });
            }
        }

        return response(404, {
            message: "Route not found."
        });
    };
}

// Đọc biến môi trường
function requireEnv(name: string): string {
    const value = process.env[name];

    if (!value) {
        throw new Error(`Missing environment variable: ${name}`);
    }

    return value;
}

let sqsService: SqsService | undefined;
let orderRepository: OrderRepository | undefined;

// Handler thực tế sử dụng các dịch vụ AWS
export const handler = createApiHandler({

    async sendOrder(order) {
        if (!sqsService) {
            const region = validateLabRegion(process.env.AWS_REGION);

            sqsService = new SqsService(
                new SQSClient({ region }),
                requireEnv("ORDERS_QUEUE_URL")
            );
        }

        return sqsService.sendOrder(order);
    },

    async findOrder(orderId) {
        if (!orderRepository) {
            const region = validateLabRegion(process.env.AWS_REGION);

            const client = DynamoDBDocumentClient.from(
                new DynamoDBClient({ region })
            );

            orderRepository = new OrderRepository(
                client,
                requireEnv("ORDERS_TABLE_NAME")
            );
        }

        return orderRepository.findById(orderId);
    }
});
