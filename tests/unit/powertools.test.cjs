const {
    BatchProcessor,
    EventType,
    processPartialResponse
} = require("@aws-lambda-powertools/batch");

const {
    IdempotencyConfig,
    makeIdempotent
} = require("@aws-lambda-powertools/idempotency");

const {
    DynamoDBPersistenceLayer
} = require("@aws-lambda-powertools/idempotency/dynamodb");

const {
    Logger
} = require("@aws-lambda-powertools/logger");

const {
    IDEMPOTENCY_TTL_SECONDS,
    createBatchProcessor,
    createIdempotencyConfig,
    createLogger
} = require("../../dist/config/powertools.js");

describe("Kiểm tra cấu hình Powertools", () => {

    test("Khởi tạo cấu hình Idempotency", () => {
        const config = createIdempotencyConfig();

        expect(config).toBeInstanceOf(IdempotencyConfig);
    });

    test("Thời gian hiệu lực Idempotency là 24 giờ", () => {
        expect(IDEMPOTENCY_TTL_SECONDS).toBe(86400);
    });

    test("Thư viện hỗ trợ makeIdempotent", () => {
        expect(typeof makeIdempotent).toBe("function");
    });

    test("Thư viện hỗ trợ DynamoDB Persistence Layer", () => {
        expect(typeof DynamoDBPersistenceLayer).toBe("function");
    });

    test("Khởi tạo Powertools Logger", () => {
        const logger = createLogger();

        expect(logger).toBeInstanceOf(Logger);
    });

    test("Khởi tạo Powertools BatchProcessor cho SQS Standard", () => {
        const processor = createBatchProcessor();

        expect(processor).toBeInstanceOf(BatchProcessor);
        expect(processor.eventType).toBe(EventType.SQS);
        expect(typeof processPartialResponse).toBe("function");
    });
});
