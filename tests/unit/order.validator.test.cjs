
const {
    isValidId,
    isValidOrderInput
} = require("../../dist/validators/order.validator.js");

const order = {
    orderId: "ORD-001",
    productId: "PROD-001",
    quantity: 2,
    unitPrice: 150000
};

describe("Kiểm tra dữ liệu đơn hàng", () => {

    test("Chấp nhận đơn hàng hợp lệ", () => {
        expect(isValidOrderInput(order)).toBe(true);
    });

    test("Từ chối orderId không hợp lệ", () => {
        expect(isValidId("")).toBe(false);
        expect(isValidId("ORD 001")).toBe(false);
        expect(isValidId("A".repeat(65))).toBe(false);
    });

    test("Từ chối quantity không hợp lệ", () => {
        for (const quantity of [0, -1, 101, 1.5, "2"]) {
            expect(isValidOrderInput({
                ...order,
                quantity
            })).toBe(false);
        }
    });

    test("Từ chối unitPrice không hợp lệ", () => {
        for (const unitPrice of [-1, 1.5, 10000001, "150000"]) {
            expect(isValidOrderInput({
                ...order,
                unitPrice
            })).toBe(false);
        }
    });

    test("Chấp nhận các giá trị biên hợp lệ", () => {
        expect(isValidOrderInput({
            ...order,
            quantity: 1,
            unitPrice: 0
        })).toBe(true);

        expect(isValidOrderInput({
            ...order,
            quantity: 100,
            unitPrice: 10000000
        })).toBe(true);
    });

    test("Từ chối trường ngoài contract", () => {
        expect(isValidOrderInput({
            ...order,
            totalAmount: 1000
        })).toBe(false);
    });

    test("Từ chối dữ liệu thiếu thuộc tính", () => {
        expect(isValidOrderInput({
            orderId: "ORD-001"
        })).toBe(false);
    });

    test("Từ chối dữ liệu không phải object", () => {
        for (const value of [null, undefined, [], "order", 123]) {
            expect(isValidOrderInput(value)).toBe(false);
        }
    });

});
