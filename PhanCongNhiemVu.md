
# PHÂN CÔNG NHIỆM VỤ
## Đề tài: Ứng dụng quản lý kho nguyên liệu quán ăn

### 1. Mục tiêu dự án
Xây dựng chương trình Python hỗ trợ quán ăn quản lý nguyên liệu, nhập kho, xuất kho, thống kê tồn kho, cảnh báo nguyên liệu sắp hết, theo dõi hạn sử dụng và lưu trữ dữ liệu.

### 2. Phân công thành viên

Nhóm giữ nguyên nhiệm vụ lập trình theo file phân công và thống nhất quy ước đặt tên chung trước khi ghép mã; tên hàm trong báo cáo được đối chiếu với tên hàm, tên lớp thực tế trong mã nguồn.
Thành viên	                    | Module phụ trách                          |	Nhiệm vụ chính
TV1 – Nguyễn Rah Lan Tuyết Trâm |	services/ingredient_service.py            |	Quản lý danh mục nguyên liệu: thêm, sửa, ẩn xóa, tìm kiếm, hiển thị danh sách; kiểm tra                                                                             mã trùng,trường bắt buộc và số lượng không âm.
TV2 – Trương Như Phúc	          | services/order_service.py; khối nhập kho  |	Quản lý đơn đặt hàng và nhập kho: tạo đơn, phản hồi của nhà cung cấp, ghi phiếu nhận,                                                                               tạo lô và biến động IN.
TV3 – Trương Hồng Phúc	        | services/stock_service.py (xuất – kiểm kê)| 	Lập phiếu xuất theo FEFO, phê duyệt phiếu; mở đợt kiểm kê, duyệt và điều chỉnh tồn                                                                                 theo chênh lệch.
TV4 – Tiêu Thị Thu Thủy         |	services/report_service.py; cảnh báo      |	Cảnh báo tồn thấp, cảnh báo sắp hết hạn, báo cáo Nhập – Xuất – Điều chỉnh – Tồn và                                                                                   xuất file CSV.
Cả nhóm                         | main.py; core/; seed_data.py	            |  Thiết kế cơ sở dữ liệu, tích hợp module thành chương trình hoàn chỉnh và chạy kiểm                                                                                   thử tổng thể.

### 3. Quy ước chung
- Mã nguyên liệu sử dụng tên biến `ma`.
- Tên nguyên liệu sử dụng tên biến `ten`.
- Đơn vị tính sử dụng tên biến `don_vi`.
- Số lượng tồn sử dụng tên biến `so_luong`.
- Đơn giá sử dụng tên biến `don_gia`.
- Tên hàm thêm bắt đầu bằng `them_`.
- Tên hàm sửa bắt đầu bằng `sua_`.
- Tên hàm xóa bắt đầu bằng `xoa_`.
- Tên hàm hiển thị bắt đầu bằng `hien_thi_`.
- Không tự ý thay đổi tên hàm hoặc cấu trúc dữ liệu đã thống nhất nếu chưa trao đổi với nhóm.

