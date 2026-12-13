GHI CHU PHIEN BAN DA SUA - KHO NGUYEN LIEU PYTHON

1. services/report_service.py
- Tach tong hop stock_movements va stock_lots thanh hai CTE rieng de tranh nhan doi so lieu khi JOIN.
- Bo sung loc ngay bat dau va ngay ket thuc cho cac giao dich.
- Ton kho hien tai van duoc tinh theo so luong con lai cua cac lo hang.

2. core/audit.py va cac services
- Dua lenh ghi audit log vao truoc conn.commit() de log va nghiep vu duoc luu trong cung transaction.
- Giu lai gia tri 0, False va chuoi rong trong old_value/new_value thay vi doi thanh NULL.

3. core/auth.py
- Xu ly rieng truong hop session=None trong require_permission(), tranh loi AttributeError.

4. services/stock_service.py
- Sua created_by cua giao dich xuat kho tu session.org_id thanh session.user_id.

5. app_single_file.py
- Cap nhat cac loi tuong ung vi run.bat/run.sh co the dung file nay lam phuong an du phong.

KIEM TRA DA THUC HIEN
- Compile syntax: tat ca file Python bien dich thanh cong.
- Import: cac module core, services, ui, main.py va app_single_file.py import thanh cong.
- Test bao cao: tong nhap/xuat khong bi nhan doi khi co nhieu giao dich; loc ngay hoat dong.
- Test audit: audit log duoc luu cung transaction va giu gia tri 0/False.
- Test phan quyen: session=None tra ve PermissionDenied dung cach.

CACH CHAY
- Windows: chay run.bat hoac mo terminal tai thu muc du an va chay: python main.py
- Linux/macOS: chay ./run.sh hoac python3 main.py

Luu y: Moi truong kiem thu hien tai khong mo cua so Tkinter de kiem thu GUI tuong tac. Can chay tren may co giao dien de kiem tra thao tac bang chuot va ban phim truoc khi nop.
