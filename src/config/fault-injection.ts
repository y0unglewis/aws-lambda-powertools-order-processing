import { isValidId } from "../validators/order.validator";

export type FaultConfig =
    | { mode: "off" }
    | { mode: "transient" | "persistent" | "post_write_crash"; orderId: string };

export class SimulatedTransientError extends Error {
    constructor() {
        super("Controlled transient test fault.");
        this.name = "SimulatedTransientError";
    }
}

export class SimulatedPersistentError extends Error {
    constructor() {
        super("Controlled persistent test fault.");
        this.name = "SimulatedPersistentError";
    }
}

export class SimulatedPostWriteCrashError extends Error {
    constructor() {
        super("Controlled post-write crash test fault.");
        this.name = "SimulatedPostWriteCrashError";
    }
}

export class InvalidFaultMetadataError extends Error {
    constructor() {
        super("Invalid receive count metadata for controlled fault injection.");
        this.name = "InvalidFaultMetadataError";
    }
}

// Chỉ bật từ cấu hình Lambda, không lấy chế độ lỗi từ request.
export function readFaultConfig(env: NodeJS.ProcessEnv): FaultConfig {
    const mode = env.ORDER_TEST_FAULT_MODE ?? "off";

    if (mode === "off") {
        return { mode };
    }

    const orderId = env.ORDER_TEST_FAULT_ORDER_ID;

    if (
        (mode !== "transient" &&
            mode !== "persistent" &&
            mode !== "post_write_crash") ||
        !isValidId(orderId) ||
        !/^W3\d{2}-\d{14}-FAULT$/.test(orderId)
    ) {
        throw new Error("Invalid order test fault configuration.");
    }

    return { mode, orderId };
}

// Lỗi xảy ra trước khi gọi Idempotency và lưu nghiệp vụ.
// Hai lần nhận đầu thất bại (transient), hoặc mọi lần nhận đều thất bại (persistent).
export function injectTestFault(
    config: FaultConfig,
    orderId: string,
    receiveCount: number | null
): void {
    if (
        config.mode === "off" ||
        config.mode === "post_write_crash" ||
        config.orderId !== orderId
    ) {
        return;
    }

    if (config.mode === "persistent") {
        throw new SimulatedPersistentError();
    }

    // Không báo thành công nếu metadata lần nhận bị thiếu hoặc sai.
    if (
        receiveCount === null ||
        !Number.isInteger(receiveCount) ||
        receiveCount < 1 ||
        receiveCount <= 2
    ) {
        throw new SimulatedTransientError();
    }
}

// Lỗi có kiểm soát xảy ra SAU khi ghi bảng Orders thành công nhưng trước khi
// hoàn tất bản ghi Idempotency (phục vụ kiểm thử TC08, không phải hard runtime crash).
export function injectPostWriteFault(
    config: FaultConfig,
    orderId: string,
    receiveCount: number | null
): void {
    if (config.mode !== "post_write_crash" || config.orderId !== orderId) {
        return;
    }

    // Không dùng lỗi metadata để giả lập SimulatedPostWriteCrashError; báo lỗi riêng rõ ràng.
    if (
        receiveCount === null ||
        !Number.isInteger(receiveCount) ||
        receiveCount < 1
    ) {
        throw new InvalidFaultMetadataError();
    }

    if (receiveCount === 1) {
        throw new SimulatedPostWriteCrashError();
    }
}
