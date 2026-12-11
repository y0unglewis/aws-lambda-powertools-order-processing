const { validateLabRegion } = require("../../dist/config/region.js");

describe("Kiểm tra khu vực Learner Lab", () => {
  test("Chấp nhận us-east-1", () => {
    expect(validateLabRegion("us-east-1")).toBe("us-east-1");
  });

  test("Chấp nhận us-west-2", () => {
    expect(validateLabRegion("us-west-2")).toBe("us-west-2");
  });

  test("Từ chối khu vực ngoài phạm vi", () => {
    expect(() => validateLabRegion("ap-southeast-1")).toThrow("Select us-east-1 or us-west-2");
  });

  test("Từ chối giá trị thiếu hoặc rỗng", () => {
    expect(() => validateLabRegion(undefined)).toThrow();
    expect(() => validateLabRegion("")).toThrow();
  });
});
