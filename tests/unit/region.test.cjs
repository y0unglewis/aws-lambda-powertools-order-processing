const { validateLabRegion } = require("../../dist/config/region.js");

describe("Learner Lab region validation", () => {
  test("allows us-east-1", () => {
    expect(validateLabRegion("us-east-1")).toBe("us-east-1");
  });

  test("allows us-west-2", () => {
    expect(validateLabRegion("us-west-2")).toBe("us-west-2");
  });

  test("rejects another region", () => {
    expect(() => validateLabRegion("ap-southeast-1")).toThrow("Select us-east-1 or us-west-2");
  });

  test("rejects a missing or blank value", () => {
    expect(() => validateLabRegion(undefined)).toThrow();
    expect(() => validateLabRegion("")).toThrow();
  });
});
