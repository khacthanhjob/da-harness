# Quy tắc thiết kế riêng của báo cáo mẫu

Bổ sung cho `harness/design/DESIGN_RULES.md`. Khi hai bên khác nhau, theo file này.

- Theme: `design/thanh-theme.json`. **File chưa có trong repo**, cần lấy từ project HOR Dashboard rồi chạy `apply_theme_overrides.py`.
- Card không có đường kẻ (Divider) giữa chỉ số chính và chỉ số con (`design/theme_overrides.json`).
- Tên chart bằng tiếng Việt, dùng "cùng kỳ", không dùng "cùng kì".
- "Cùng kỳ (trọn kỳ)" dùng measure `YoY Full`, "cùng kỳ đến ngày" dùng `YoY ToDate`. Năm chưa hết thì tăng trưởng dùng `YoY ToDate`.
- Hàng KPI nằm trên cùng, dưới thanh tiêu đề; tiếp theo là xu hướng và so sánh; bảng chi tiết ở cuối.

| Chưa đạt | Đạt |
| --- | --- |
| Tỉnh | Doanh thu thuần theo tỉnh (triệu đồng) |
| Ngành | Tỷ trọng doanh thu theo ngành (%) |
| Doanh thu Hiện tại so với Cùng kì | Doanh thu theo tháng, năm nay so với cùng kỳ (tỷ đồng) |
