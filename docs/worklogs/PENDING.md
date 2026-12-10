# Nhật ký chờ xác nhận — chưa tính giờ

Các mục sau là công việc sinh viên đã báo trong chat, nhưng chưa xác nhận ngày thực tế hoặc thời lượng; lịch báo cáo đã có, xem REPORT_SCHEDULE.md. Không tính vào SUMMARY.

| Mã chờ xác nhận | Mã nhiệm vụ | Người thực hiện | Công việc đã báo | Minh chứng | Ngày / phút | Trạng thái |
|---|---|---|---|---|---|---|
| pending-001 | W1-01 | y0unglewis | Đổi tên repo sang aws-lambda-powertools-order-processing | Repository hiện tại | Chưa xác nhận | PENDING |
| pending-002 | W1-01 | y0unglewis | Review/merge PR #1 (chỉ xác nhận merge, chưa xác nhận thời gian review) | [PR #1](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/1) | Chưa xác nhận | PENDING |
| pending-003 | W1-01 | y0unglewis | Xác nhận đã merge PR #34 vào develop | [PR #34](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/34) | Chưa xác nhận | PENDING |
| pending-004 | W1-02 | y0unglewis | Chuẩn bị nội dung học Serverless, Lambda và API Gateway; chưa xác nhận đã học | [Issue #3](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/3) | Ngày và số phút học thực tế chưa xác nhận | PENDING |
| pending-005 | W1-01 | y0unglewis | Đã hợp nhất các PR #35, #36, #37, #38; thời gian thực tế chưa xác nhận | [PR #35](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/35), [PR #36](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/36), [PR #37](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/37), [PR #38](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/38) | Chưa xác nhận | PENDING |

| pending-006 | W1-01 | y0unglewis | PR #39 đã hợp nhất; Issue #2 đã đóng (trạng thái xác minh trên GitHub) | [PR #39](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/39), [Issue #2](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/2) | 10/12/2026: ngày ghi nhận; số phút thực tế chưa xác nhận | PENDING |

## Công việc được AI hỗ trợ

Tính thời gian thực tế dành cho nghiên cứu, thảo luận với AI, soạn và điều chỉnh yêu cầu, đọc hiểu, rà soát, kiểm thử, sửa mã, nghiệm thu và hợp nhất PR. Chỉ loại trừ thời gian AI tự thực thi khi không trực tiếp tham gia và thời gian nghỉ. Không tính trùng, không lấy thời gian CI/commit làm giờ công; chỉ cộng số phút đã xác nhận.

- 2026-12-05: ChatGPT hỗ trợ tạo tài liệu quản lý, branch develop, 32 issues và labels theo yêu cầu; [W1-01](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/2). Giờ sinh viên chưa xác nhận; không ghi thời lượng agent chạy vào worklog.
- Khi chuyển pending sang weekly, ghi session ID và trạng thái MOVED, không cộng lại.
