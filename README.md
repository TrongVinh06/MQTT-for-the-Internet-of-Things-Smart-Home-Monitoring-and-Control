# Smart Home MQTT

Mô phỏng hệ thống nhà thông minh dùng Python, MQTT và Eclipse Mosquitto. Cảm biến, điều hòa, còi, vòi phun và robot trong project đều là thiết bị phần mềm, không điều khiển phần cứng thật.

## Yêu cầu

- Windows 10/11
- Python 3.11 trở lên
- Eclipse Mosquitto

## Cài đặt

Mở PowerShell tại thư mục project đã clone:

    py -m venv .venv
    .\.venv\Scripts\python.exe -m pip install --upgrade pip
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    Copy-Item .env.example .env

Nếu cổng 1883 đã được một Mosquitto khác sử dụng, hãy dùng broker đang chạy sẵn hoặc dừng broker đó trước khi chạy cấu hình bên dưới.

## Chạy demo

Mở các cửa sổ PowerShell riêng tại thư mục project.

Cửa sổ 1, chạy broker:

    mosquitto -c .\mosquitto\mosquitto.conf -v

Cửa sổ 2, chạy mô phỏng thiết bị:

    .\.venv\Scripts\python.exe -m smart_home.device_simulator

Cửa sổ 3, chạy bộ điều khiển:

    .\.venv\Scripts\python.exe -m smart_home.controller

Cửa sổ 4, chạy cảm biến:

    .\.venv\Scripts\python.exe -m smart_home.sensor_simulator

Cửa sổ 5, chạy dashboard:

    .\.venv\Scripts\python.exe -m smart_home.dashboard

Mở http://127.0.0.1:5000. Trong terminal cảm biến, có thể nhập motion, clear, fire, poweroff, poweron hoặc quit.

## Kịch bản và công cụ

Khi broker, controller và device simulator đang chạy, chạy một kịch bản trong PowerShell khác:

    .\.venv\Scripts\python.exe -m smart_home.demo_scenarios intrusion
    .\.venv\Scripts\python.exe -m smart_home.demo_scenarios fire
    .\.venv\Scripts\python.exe -m smart_home.demo_scenarios power-loss

So sánh số bản tin nhận được theo QoS:

    .\.venv\Scripts\python.exe -m smart_home.qos_experiment --count 50

## Cấu trúc

- smart_home/ chứa MQTT clients, bộ điều khiển, dashboard và công cụ demo.
- smart_home/web/ chứa giao diện dashboard.
- mosquitto/ chứa cấu hình broker mẫu.
- tests/ chứa kiểm thử.
- .env.example liệt kê các giá trị cấu hình mẫu. Tệp .env cục bộ không được đưa vào repo.

## Giới hạn

Các thiết bị và cảm biến chỉ được mô phỏng bằng phần mềm. MQTT QoS mô tả độ tin cậy giao nhận bản tin theo giao thức, không xác nhận thiết bị vật lý đã hoàn thành hành động.
