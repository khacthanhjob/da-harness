# Quy tắc thiết kế báo cáo Power BI

Áp dụng cho mọi trang tạo mới hoặc chỉnh sửa. Mục có mã (T1, L1...) được `harness/scripts/check_report_design.py` kiểm tra tự động; các mục còn lại phải tự xem.

## 1. Theme

- Dùng theme `harness/design/themes/thanh-theme.json` (**View > Themes > Browse for themes**).
- Màu và font lấy từ theme. Không gõ mã màu riêng cho từng visual, trừ màu mang ý nghĩa cố định (tốt/xấu, thương hiệu).
- Một đối tượng giữ một màu trên mọi trang. Ví dụ "Kế hoạch" không đổi màu giữa hai trang.
- Card không có đường kẻ (Divider) giữa chỉ số chính và chỉ số con. Theme đã tắt sẵn; không bật lại ở từng card.
- Không dùng màu làm dấu hiệu duy nhất: tăng/giảm cần thêm dấu +/− hoặc mũi tên.

## 2. Tên chart

- **T1.** Mọi chart, bảng và bản đồ phải bật tiêu đề và tự đặt tên. Không để trống, không dùng tên Power BI tự sinh.
- **T2.** Tên phải đủ để hiểu khi chụp riêng chart đó gửi đi: **[Chỉ số] theo [chiều phân tích] [phạm vi/so sánh] (đơn vị)**. Script nhắc khi tên ngắn hơn 4 từ.
- **T3.** Không có hai chart trùng tên trên cùng một trang.
- **T4.** Không lặp từ liền nhau ("theo theo"). Script không bắt được lỗi chính tả khác, cần đọc lại.
- Viết hoa chữ đầu câu, không viết tắt nội bộ, dùng thống nhất một thuật ngữ ("cùng kỳ", không lẫn "cùng kì").
- Chart so với cùng kỳ phải nói rõ loại: "cùng kỳ (trọn kỳ)" dùng measure `YoY Full`, "cùng kỳ đến ngày" dùng `YoY ToDate`. Năm chưa hết thì tăng trưởng dùng `YoY ToDate`.
- Thẻ KPI phải có nhãn chỉ số, đơn vị và kỳ so sánh.
- Card có chỉ số con tạo bằng `harness/scripts/build_card.py`. Tiêu đề, nhãn ▲▼ và màu lấy từ measure; không gắn quy tắc màu bằng tay ở từng card.

| Chưa đạt | Đạt |
| --- | --- |
| Tỉnh | Doanh thu thuần theo tỉnh (triệu đồng) |
| Ngành | Tỷ trọng doanh thu theo ngành (%) |
| Nhóm hàng | Doanh thu theo nhóm hàng (triệu đồng) |
| Dòng tiền thuần | Dòng tiền thuần theo tháng (tỷ đồng) |
| Doanh thu Hiện tại so với Cùng kì | Doanh thu theo tháng, năm nay so với cùng kỳ (tỷ đồng) |

Tên đơn vị trong bảng chỉ là ví dụ: ghi đúng đơn vị mà chart đang hiển thị.

## 3. Bố cục

Đọc từ trên xuống, từ tổng quan đến chi tiết:

```text
┌──────────────────────────────────────────────┐
│ Tên trang                 Bộ lọc: kỳ, khu vực │
├──────────┬──────────┬──────────┬─────────────┤
│ KPI 1    │ KPI 2    │ KPI 3    │ KPI 4       │  Đang ở đâu?
├──────────┴──────────┴────┬─────┴─────────────┤
│ Xu hướng theo thời gian  │ So sánh theo nhóm │  Vì sao?
├──────────────────────────┴───────────────────┤
│ Bảng chi tiết                                │  Cụ thể là gì?
└──────────────────────────────────────────────┘
```

- **L1.** Không visual nào tràn ra ngoài trang.
- **L2.** Các chart không đè lên nhau. Trường hợp cố ý chuyển qua lại bằng bookmark thì bỏ qua cảnh báo.
- **L3.** Mép trái và mép trên phải thẳng hàng. Lệch 1–4 px là lỗi căn, không phải chủ ý.
- **L4.** Tối đa 8 chart, bảng, bản đồ mỗi trang. Nhiều hơn thì tách trang hoặc dùng drill-through.
- Lề trang 24 px, khoảng cách giữa các visual 16 px, cỡ trang giống nhau trong cả báo cáo (mặc định 1600 × 900).
- Các KPI cùng hàng có cùng kích thước. Bộ lọc nằm cùng một chỗ trên mọi trang.
- Mỗi trang trả lời một câu hỏi chính; chart quan trọng nhất lớn nhất và nằm phía trên bên trái.

## 4. Khả năng tiếp cận

- **A1.** Mọi chart có văn bản thay thế (**Format > General > Alt text**), một câu nêu chart cho biết điều gì. Người dùng trình đọc màn hình chỉ nghe được phần này.

## 5. Chọn loại chart

| Cần thể hiện | Dùng | Tránh |
| --- | --- | --- |
| Xu hướng theo thời gian | Đường | Tròn |
| So sánh, xếp hạng | Thanh ngang, sắp giảm dần | Treemap khi cần so chính xác |
| Tỷ trọng, tối đa 5 phần | Donut hoặc thanh 100% | Tròn nhiều hơn 5 phần |
| Thực hiện so với kế hoạch | Cột kèm đường mục tiêu | Hai chart rời nhau |
| Quan hệ giữa hai chỉ số | Scatter | Hai trục Y |
| Tra số cụ thể | Bảng, ma trận | Chart gắn nhãn kín mọi điểm |

- Trục giá trị của chart cột và thanh bắt đầu từ 0.
- Số liệu rút gọn thống nhất trong một trang (cùng triệu hoặc cùng tỷ), tối đa 1–2 số thập phân.

## 6. Kiểm tra trước khi giao

```powershell
python harness\scripts\check_report_design.py "source\<Tên báo cáo>.pbix"
```

Script đọc được `.pbix` và thư mục `.Report` (định dạng PBIR), chỉ đọc, không sửa báo cáo. `LỖI` phải sửa hết; `NHẮC` cần xem lại từng mục.
