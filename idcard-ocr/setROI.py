import cv2

drawing = False
roi_pts = []

def draw_rectangle(event, x, y, flags, param):
    global drawing, roi_pts
    if event == cv2.EVENT_LBUTTONDOWN:
        drawing = True
        roi_pts = [(x, y)]
    elif event == cv2.EVENT_MOUSEMOVE and drawing:
        if len(roi_pts) == 1:
            roi_pts.append((x, y))
        else:
            roi_pts[1] = (x, y)
    elif event == cv2.EVENT_LBUTTONUP:
        drawing = False
        if len(roi_pts) == 1:
            roi_pts.append((x, y))
        else:
            roi_pts[1] = (x, y)

def set_roi_and_save(filepath="roi_config.txt"):
    global roi_pts
    cap = cv2.VideoCapture(0)
    print("🖱️ ROI를 드래그하여 민증 인식 범위를 설정하세요. 완료 후 's' 키를 눌러 저장, 'q' 키로 종료.")

    cv2.namedWindow("🔲 ROI 설정창")
    cv2.setMouseCallback("🔲 ROI 설정창", draw_rectangle)

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        clone = frame.copy()
        if len(roi_pts) == 2:
            cv2.rectangle(clone, roi_pts[0], roi_pts[1], (0, 255, 255), 2)

        cv2.imshow("🔲 ROI 설정창", clone)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("s") and len(roi_pts) == 2:
            x1, y1 = roi_pts[0]
            x2, y2 = roi_pts[1]
            x1, x2 = min(x1, x2), max(x1, x2)
            y1, y2 = min(y1, y2), max(y1, y2)
            with open(filepath, "w") as f:
                f.write(f"{x1},{y1},{x2},{y2}\n")
            print(f"✅ ROI 저장됨: x1={x1}, y1={y1}, x2={x2}, y2={y2}")
            break
        elif key == ord("q"):
            print("❌ 설정 취소")
            break

    cap.release()
    cv2.destroyAllWindows()

# 실행
set_roi_and_save("roi_config.txt")
