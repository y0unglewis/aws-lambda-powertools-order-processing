import { isValidId } from "../validators/order.validator";

export type FaultConfig =
    | { mode: "off" }
    | {
        mode:
            | "transient"
            | "persistent"
            | "post_write_crash"
            | "post_write_hard_crash";
        orderId: string;
    }
    | {
        mode: "post_write_timeout";
        orderId: string;
        timeoutDelayMs: number;
    };

export const DEFAULT_TIMEOUT_DELAY_MS = 15000;
export const MIN_TIMEOUT_DELAY_MS = 1000;
export const MAX_TIMEOUT_DELAY_MS = 30000;

export type PostWriteFaultHooks = {
    sleepMs?: (ms: number) => Promise<void>;
    terminateProcess?: () => never | void;
};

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

export class SimulatedTimeoutFaultNotTerminatedError extends Error {
    constructor() {
        super("Post-write timeout fault delay completed without runtime termination.");
        this.name = "SimulatedTimeoutFaultNotTerminatedError";
    }
}

export class InvalidFaultMetadataError extends Error {
    constructor() {
        super("Invalid receive count metadata for controlled fault injection.");
        this.name = "InvalidFaultMetadataError";
    }
}

function isPostWriteMode(mode: FaultConfig["mode"]): boolean {
    return (
        mode === "post_write_crash" ||
        mode === "post_write_timeout" ||
        mode === "post_write_hard_crash"
    );
}

function parseTimeoutDelayMs(raw: string | undefined): number {
    if (raw === undefined || raw === "") {
        return DEFAULT_TIMEOUT_DELAY_MS;
    }

    if (!/^\d+$/.test(raw)) {
        throw new Error("Invalid order test fault configuration.");
    }

    const parsed = Number(raw);

    if (
        !Number.isInteger(parsed) ||
        parsed < MIN_TIMEOUT_DELAY_MS ||
        parsed > MAX_TIMEOUT_DELAY_MS
    ) {
        throw new Error("Invalid order test fault configuration.");
    }

    return parsed;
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
            mode !== "post_write_crash" &&
            mode !== "post_write_timeout" &&
            mode !== "post_write_hard_crash") ||
        !isValidId(orderId) ||
        !/^W[34]\d{2}-\d{14}-FAULT$/.test(orderId)
    ) {
        throw new Error("Invalid order test fault configuration.");
    }

    if (mode === "post_write_timeout") {
        return {
            mode,
            orderId,
            timeoutDelayMs: parseTimeoutDelayMs(env.ORDER_TEST_TIMEOUT_DELAY_MS)
        };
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
        isPostWriteMode(config.mode) ||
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

// Áp dụng lỗi sau khi đã ghi bảng Orders nhưng trước khi hoàn tất bản ghi Idempotency:
// - post_write_crash: ngoại lệ JS có kiểm soát (TC08).
// - post_write_timeout: chờ quá Lambda timeout 10s để AWS runtime tự kết thúc invocation.
// - post_write_hard_crash: gửi SIGKILL tới chính tiến trình Node.js để tạo hard runtime crash.
export async function applyPostWriteFault(
    config: FaultConfig,
    orderId: string,
    receiveCount: number | null,
    hooks: PostWriteFaultHooks = {}
): Promise<void> {
    if (
        config.mode === "off" ||
        !isPostWriteMode(config.mode) ||
        config.orderId !== orderId
    ) {
        return;
    }

    if (
        receiveCount === null ||
        !Number.isInteger(receiveCount) ||
        receiveCount < 1
    ) {
        throw new InvalidFaultMetadataError();
    }

    if (receiveCount !== 1) {
        return;
    }

    if (config.mode === "post_write_crash") {
        throw new SimulatedPostWriteCrashError();
    }

    if (config.mode === "post_write_timeout") {
        const sleepMs = hooks.sleepMs ?? (
            (ms: number) => new Promise<void>(resolve => setTimeout(resolve, ms))
        );
        await sleepMs(config.timeoutDelayMs);
        throw new SimulatedTimeoutFaultNotTerminatedError();
    }

    const terminateProcess = hooks.terminateProcess ?? (() => {
        process.kill(process.pid, "SIGKILL");
    });
    terminateProcess();
    throw new Error("Hard crash hook did not terminate process.");
}
