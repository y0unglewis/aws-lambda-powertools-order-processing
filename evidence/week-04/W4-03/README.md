# W4-03 — Cost Explorer và ngân sách Learner Lab

Thu thập ngày 01/01/2027 trên account `507796976785`. Cost Explorer là giao diện Global, kỳ dữ liệu 01–31/12/2026, nhóm Service, chỉ số Unblended cost. CSV có 31 dòng theo ngày và một dòng tổng, với 10 cột dịch vụ. Tổng hiển thị `-$0.00`, giá trị CSV `-1.746e-7 USD`. Dữ liệu chưa lọc theo tag. Learner Lab hiển thị Used $0.10 of $50 (0,2%).

- [Monthly](W4-03-cost-explorer-by-service.png)
- [Daily](W4-03-cost-explorer-daily.png)
- [Breakdown](W4-03-cost-explorer-breakdown.png)
- [CSV đã tải](W4-03-cost-explorer-by-service.csv)
- [Ngân sách Learner Lab](W4-03-learner-lab-final-budget.png)

Các bản trong thư mục này được sao chép nguyên byte và giữ mtime từ [thư mục demo](../W4-06/). Xem [phân tích chi phí](../../../docs/knowledge/W4-03-Cost-Analysis.md) để đối chiếu mô hình benchmark.

Ảnh sau final cleanup ngày 01/01/2027 hiển thị **$0.10 / $50 (0,2%)** sử dụng tích lũy ở cấp Learner Lab. Chi phí riêng của đồ án chưa xác định từ billing do kỳ Cost Explorer 01–31/12/2026 được nhóm theo Service, chưa lọc theo tag. Các số benchmark và mô phỏng tháng là ước tính trước Free Tier. [Ảnh sau final cleanup](../W4-07/W4-07-05-final-budget.png).
