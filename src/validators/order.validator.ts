
import { OrderInput } from "../models/order";

// Kiểm tra định dạng ID
export function isValidId(value: unknown): value is string {
    return typeof value === "string"
        && /^[A-Za-z0-9-]{1,64}$/.test(value);
}

// Kiểm tra dữ liệu đơn hàng
export function isValidOrderInput(
    value: unknown
): value is OrderInput {
    if (
        typeof value !== "object"
        || value === null
        || Array.isArray(value)
    ) {
        return false;
    }

    const data = value as Record<string, unknown>;

    const allowedFields = [
        "orderId",
        "productId",
        "quantity",
        "unitPrice"
    ];

    // Không chấp nhận thuộc tính ngoài contract
    if (Object.keys(data).some(
        key => !allowedFields.includes(key)
    )) {
        return false;
    }

    return isValidId(data.orderId)
        && isValidId(data.productId)
        && typeof data.quantity === "number"
        && Number.isInteger(data.quantity)
        && data.quantity >= 1
        && data.quantity <= 100
        && typeof data.unitPrice === "number"
        && Number.isInteger(data.unitPrice)
        && data.unitPrice >= 0
        && data.unitPrice <= 10000000;
}
