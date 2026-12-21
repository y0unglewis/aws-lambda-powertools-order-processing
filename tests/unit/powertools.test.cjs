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
    Metrics
} = require("@aws-lambda-powertools/metrics");

const {
    IDEMPOTENCY_TTL_SECONDS,
    METRICS_NAMESPACE,
    METRICS_SERVICE_NAME,
    createBatchProcessor,
    createIdempotencyConfig,
    createLogger,
    createMetrics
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

    test("Khởi tạo Powertools Metrics với namespace và service dimension cố định", () => {
        expect(METRICS_NAMESPACE).toBe("OrderProcessing");
        expect(METRICS_SERVICE_NAME).toBe("order-processing");

        const metrics = createMetrics();
        expect(metrics).toBeInstanceOf(Metrics);

        metrics.addMetric("OrdersReceived", "Count", 1);
        const emf = metrics.serializeMetrics();
        expect(emf._aws.CloudWatchMetrics[0].Namespace).toBe("OrderProcessing");
        expect(emf._aws.CloudWatchMetrics[0].Dimensions).toEqual([["service"]]);
        expect(emf.service).toBe("order-processing");
        metrics.clearMetrics();
    });
});
