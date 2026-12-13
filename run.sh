#!/bin/bash
echo "Đang khởi chạy Ứng dụng Quản lý Kho Nguyên liệu..."
cd "$(dirname "$0")"
python3 main.py || python3 app_single_file.py
