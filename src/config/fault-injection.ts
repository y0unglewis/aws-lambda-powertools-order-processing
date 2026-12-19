import { isValidId } from "../validators/order.validator";

export type FaultConfig =
    | { mode: "off" }
    | { mode: "transient" | "persistent"; orderId: string };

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

// Chỉ bật từ cấu hình Lambda, không lấy chế độ lỗi từ request.
export function readFaultConfig(env: NodeJS.ProcessEnv): FaultConfig {
    const mode = env.ORDER_TEST_FAULT_MODE ?? "off";

    if (mode === "off") {
        return { mode };
    }

    const orderId = env.ORDER_TEST_FAULT_ORDER_ID;

    if (
        (mode !== "transient" && mode !== "persistent") ||
        !isValidId(orderId) ||
        !/^W3\d{2}-\d{14}-FAULT$/.test(orderId)
    ) {
        throw new Error("Invalid order test fault configuration.");
    }

    return { mode, orderId };
}

// Lỗi xảy ra trước khi gọi Idempotency và lưu nghiệp vụ.
// Hai lần nhận đầu thất bại, lần nhận sau được xử lý bình thường.
export function injectTestFault(
    config: FaultConfig,
    orderId: string,
    receiveCount: number | null
): void {
    if (config.mode === "off" || config.orderId !== orderId) {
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
