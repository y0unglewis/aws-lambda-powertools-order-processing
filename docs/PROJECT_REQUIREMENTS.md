# Yêu cầu đồ án

Nguồn: mô tả chính thức do sinh viên cung cấp khi đăng ký môn Cloud Computing đợt 2, HK1 2026–2027. Bản này tổng hợp yêu cầu; phần nghiệm thu nội bộ không phải rubric bổ sung.

## Đề tài và sản phẩm

**Idempotency, Retry, and Error-Handling Patterns with AWS Lambda Powertools** (Serverless). GVHD: Huỳnh Xuân Phụng.

- Áp dụng idempotency, retry with backoff, DLQ, partial batch failure, structured logging.
- Sản phẩm: order-processing application sử dụng Powertools (idempotency với DynamoDB, logger, metrics), tình huống gửi trùng và lỗi tạm thời, báo cáo Before/After.
- Dịch vụ bắt buộc: Lambda, SQS, DynamoDB, CloudWatch, API Gateway. Không X-Ray.
- Tối đa 2 sinh viên, 4 tuần, ít nhất 8 giờ/tuần/sinh viên; worklog tuần ghi vai trò và giờ thực tế.
- Tất cả tài nguyên phải thực sự deploy và chạy trên AWS Learner Lab. Có thể dùng AI tham khảo, sinh code, debug; ghi rõ AI-assisted; sinh viên giải thích được code/cấu hình.
- Chỉ us-east-1/us-west-2; LabRole/LabInstanceProfile, không tạo IAM user/role; EC2 nano–large, tối đa 9 instances, 32 vCPU chạy đồng thời/region; EBS tối đa 100 GB theo loại được Lab cho phép; Lambda tối đa 10 concurrent executions. Project/Owner tags, cleanup sau mỗi phiên, báo cáo chi phí cuối đợt.
- Minh chứng Console/CLI có Account ID, Region, ngày giờ; ảnh nguyên bản không crop/chỉnh sửa; source/templates trên Git; report, architecture diagram; video tối đa 10 phút.

## Tiến độ yêu cầu

Tuần 1 đã được GVHD duyệt với thiết kế và kiểm tra quyền đọc; tuần 2 kiểm chứng quyền tạo tài nguyên, deploy Baseline và ứng dụng có Powertools Idempotency/Logger; tuần 3 hoàn thiện retry/DLQ/batch/metrics, security, monitoring và tái triển khai bằng script/IaC; tuần 4 kiểm thử so sánh, cost, cleanup, báo cáo/demo và sơ đồ AWS. VPC/S3/EC2 là ví dụ nền tảng chung, không tự thêm vào đề tài nếu không cần; xác nhận GVHD khi có nghi vấn.

## Hướng phát triển (ngoài Phase 1)

Đề tài mở rộng: tiêu chuẩn độ tin cậy cho hệ thống serverless doanh nghiệp. Giai đoạn 2: kiểm thử hỗn loạn có kiểm soát đối với Lambda. Giai đoạn 3: thư viện nội bộ và danh sách kiểm tra khi rà soát. Hướng nghiên cứu: phân loại lỗi và chiến lược phục hồi. Phases 2–3 do GVHD quyết định thời gian/quy mô; giữ giới hạn lab, tái sử dụng Phase 1 IaC/source; nghiên cứu cần câu hỏi, phương pháp, đo trên AWS và so sánh cách khác.

## Nghiệm thu nội bộ đề xuất

- [ ] API, SQS, Lambda, DynamoDB hoạt động thật trên AWS; CloudWatch có logs/metrics.
- [ ] Baseline và improved có ref Git, cùng input và cấu hình đối chứng.
- [ ] Gửi trùng/đồng thời, payload conflict, crash sau write: improved không lặp side effect trong phạm vi đã kiểm thử.
- [ ] Lỗi tạm thời phục hồi; lỗi kéo dài vào DLQ; partial batch chỉ retry record lỗi; ghi rõ hành vi backoff mặc định.
- [ ] Có dữ liệu và phương pháp đo trước/sau, không tuyên bố exactly-once toàn hệ thống hoặc tiết kiệm chi phí nếu chưa đo.
- [ ] Đủ worklogs, AI disclosure, source/templates, diagram, report, evidence, video, chi phí và cleanup.

Xem [Danh sách nhiệm vụ](TASK_BREAKDOWN.md), [Quy định AWS Learner Lab](AWS_LAB_RULES.md).

## Quy cách báo cáo tuần

Nộp toàn bộ nội dung trực tiếp dạng Markdown trên website, không đính kèm tệp. Lưu ảnh và log thực tế tại evidence/week-XX/ và dẫn link trong báo cáo.

## Yêu cầu nộp cuối kỳ và Rubric

Nguồn: Student Guide & Evaluation Rubric, mục 3–7 và Appendix A/B. Báo cáo cuối kỳ khác báo cáo Markdown hằng tuần.

| Thành phần | Yêu cầu |
|---|---|
| Báo cáo cuối kỳ | PDF/DOCX, 15–30 trang, viết bằng lời của mình; giải thích mục tiêu, kiến trúc, triển khai, security, kiểm thử/monitoring, chi phí/cleanup, lỗi thực tế và bài học, đóng góp/AI, tài liệu tham khảo |
| Sơ đồ kiến trúc | AWS Icons, PNG/PDF, khớp hệ thống thực tế; lưu file nguồn chỉnh sửa |
| Source/templates | Git và README có hướng dẫn deploy/cleanup; có thể tái triển khai bằng IaC hoặc script |
| Evidence | Ảnh/log gốc theo từng bước, có Account ID, Region, ngày giờ; không crop/chỉnh sửa ảnh, không chứa credentials |
| Demo video | <=10 phút, trình bày hệ thống thực sự chạy live trên AWS |
| Worklogs | Đủ 4 tuần, >=8 giờ mỗi tuần; tổng hợp theo Appendix A |
| AI declaration | Appendix B, khai báo mỗi lần sử dụng đáng kể, yêu cầu, kết quả và cách tự kiểm tra/chỉnh sửa; bảng đóng góp, tổng giờ và chữ ký |
| Cost report | Cost Explorer theo service/tag, phân tích/tối ưu chi phí và bằng chứng cleanup; ghi rõ blocker nếu Lab hạn chế |

Rubric: Architecture 15, AWS Implementation 25, Automation 10, Security 10, Testing/Monitoring 10, Cost/Cleanup 10, Report 10, Demo 5, Process/AI Transparency 5. Authorship Check không cộng điểm nhưng xác minh điểm đồ án: 15–25 phút, 5 mục ngẫu nhiên, tự giải thích công việc, cách làm và lý do. Được xem hồ sơ của mình, AWS Console và Git history; không dùng AI/Internet/ghi chú riêng khi vấn đáp.

Tên thư mục theo mẫu P<ProjectNo>_<StudentID1>_<StudentID2>; xác nhận biến thể phù hợp với GVHD trước khi nộp. Không suy diễn mã đề tài từ topic ID.
