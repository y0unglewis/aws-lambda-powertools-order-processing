
import {
    SQSClient,
    SendMessageCommand
} from "@aws-sdk/client-sqs";

import { OrderInput, OrderEvent } from "../models/order";

export class SqsService {

    constructor(
        private readonly client: SQSClient,
        private readonly queueUrl: string
    ) {}

    // Gửi đơn hàng vào SQS
    async sendOrder(order: OrderInput): Promise<string> {
        const event: OrderEvent = {
            ...order,
            schemaVersion: 1,
            submittedAt: new Date().toISOString()
        };

        const command = new SendMessageCommand({
            QueueUrl: this.queueUrl,
            MessageBody: JSON.stringify(event)
        });

        const result = await this.client.send(command);

        if (!result.MessageId) {
            throw new Error("SQS did not return a MessageId.");
        }

        return result.MessageId;
    }
}
