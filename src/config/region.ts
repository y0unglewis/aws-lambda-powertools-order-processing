// Chỉ sử dụng các khu vực AWS được giảng viên cho phép; hàm này không gọi AWS.
export type LabRegion = "us-east-1" | "us-west-2";

export function validateLabRegion(region: string | undefined): LabRegion {
  if (region === "us-east-1" || region === "us-west-2") {
    return region;
  }

  throw new Error("Select us-east-1 or us-west-2 before using the lab.");
}
