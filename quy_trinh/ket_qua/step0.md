# Bước 0: phân tích dữ liệu

## 1. Số cặp câu và độ dài (số từ)

| Bộ | Số cặp | EN TB | EN p95 | EN max | VI TB | VI p95 | VI max |
|---|---|---|---|---|---|---|---|
| iwslt_train | 133,317 | 17.3 | 42 | 513 | 22.6 | 54 | 735 |
| phomt_train_500k | 500,000 | 13.3 | 33 | 928 | 16.9 | 44 | 1119 |
| iwslt_dev | 1,553 | 15.5 | 35 | 89 | 20.3 | 44 | 118 |
| iwslt_test | 1,268 | 18.1 | 43 | 93 | 24.1 | 56 | 118 |
| phomt_dev_1500 | 1,500 | 13.3 | 34 | 200 | 17.1 | 46 | 247 |
| phomt_dev_full | 18,719 | 13.1 | 32 | 200 | 16.8 | 43 | 247 |
| phomt_test | 19,151 | 13.8 | 34 | 122 | 17.8 | 45 | 193 |

## 2. Độ dài theo token của tokenizer Marian (giới hạn 128)

| Bộ | EN p95 | EN max | EN > 128 | VI p95 | VI max | VI > 128 |
|---|---|---|---|---|---|---|
| iwslt_train | 52 | 679 | 109 | 61 | 884 | 250 |
| phomt_train_500k | 45 | 1598 | 521 | 52 | 1759 | 706 |
| iwslt_dev | 43 | 99 | 0 | 48 | 127 | 0 |
| phomt_dev_1500 | 46 | 313 | 4 | 53 | 324 | 5 |

## 3. Câu dev/test trùng với train (IWSLT train + PhoMT 500k)

Chuẩn hoá = viết thường, bỏ dấu câu, gộp khoảng trắng. "EN hoặc VI" là tiêu chí dùng để xoá ở E2.

| Bộ | Số câu | Trùng cặp tuyệt đối | Trùng cặp (chuẩn hoá) | Trùng EN (chuẩn hoá) | Trùng VI (chuẩn hoá) | EN hoặc VI | trong đó câu ≥ 5 từ |
|---|---|---|---|---|---|---|---|
| iwslt_dev | 1,553 | 205 | 221 | 236 | 244 | 257 (16.5%) | 218 |
| iwslt_test | 1,268 | 164 | 185 | 199 | 203 | 217 (17.1%) | 182 |
| phomt_dev_1500 | 1,500 | 30 | 36 | 82 | 44 | 89 (5.9%) | 51 |
| phomt_dev_full | 18,719 | 429 | 535 | 1154 | 684 | 1275 (6.8%) | 866 |
| phomt_test | 19,151 | 704 | 908 | 1481 | 1085 | 1633 (8.5%) | 1295 |

Số cặp train sẽ bị xoá ở E2 (EN hoặc VI trùng với dev/test): **4,353** / 633,317.

Ví dụ câu dev IWSLT trùng với train (≥ 5 từ):

- This is not a finished story.
- Imagine the first piece: a man burning his life's work.
- If we were captured, first my sister and I, then she and my grandmother would drink.
- My mother worked on farms, then on a car assembly line, working six days, double shifts.
- And there were rare but searing chants of "slit-eye" and the occasional graffiti: "Asian, go home."
- There was a gathering of resolve and a quiet voice saying, "I will bypass you."
- And for that work, when I was a final year law student, I was chosen as the young Australian of the year.
- I met people from all walks of life, so many of them doing the thing they loved, living on the frontiers of possibility.

## 4. Chất lượng train

**iwslt_train**: cặp lặp (thừa) 1,145; EN = VI (chưa dịch) 156; tỉ lệ ký tự VI/EN: p0.5 0.56, p1 0.61, trung vị 1.04, p99 1.75, p99.5 1.91

**phomt_train_500k**: cặp lặp (thừa) 20; EN = VI (chưa dịch) 73; tỉ lệ ký tự VI/EN: p0.5 0.60, p1 0.64, trung vị 1.02, p99 1.65, p99.5 1.75

Ngưỡng đề xuất cho E3: tỉ lệ ký tự VI/EN trong [0.59, 1.79] (phân vị 0,5% và 99,5%), ≤ 128 token mỗi bên, bỏ cặp lặp và cặp EN = VI.

Ví dụ cặp có tỉ lệ độ dài bất thường (sẽ bị loại ở E3):

- EN: Stonebridge do nothing to give yourself away.
  VI: Stonebridge, đừng lộ mặt.
- EN: When you take them out, flip them over so that they dry evenly.
  VI: Sau đó, lật nấm lại để nấm khô đều.
- EN: We had plans.
  VI: chúng ta có những kế hoạch khác.
- EN: I ca n't get in.
  VI: Tôi không thể truy cập vào được.
- EN: This will help it to feel more real.
  VI: Điều này sẽ giúp những hình ảnh tưởng tượng của bạn có vẻ chân thực hơn.
- EN: Do not cross your ankles or bend them awkwardly while seated.
  VI: Không bắt chéo chân hay cong chân.
- EN: Afterward, simply walk away without saying anything.
  VI: Sau đó, hãy im lặng và rời đi.
- EN: Pour 2 cups (473.176 milliliters) of water into a pot.
  VI: Đổ 2 cốc (480 ml) nước vào nồi.

## 5. Ví dụ ngẫu nhiên (văn nói IWSLT và văn viết PhoMT)

**iwslt_train**

- EN: Of course not! You've got to practice 24 / 7.
  VI: Tất nhiên không! Bạn phải thực hành 24 / 7.
- EN: TS: The magnetic works are a combination of gravity and magnetism, so it's a kind of mixture of these ambient forces that influence everything.
  VI: TS: Các tác phẩm nam châm là sự kết hợp giữa trọng lực và từ trường, nên nó đại khái là sự pha trộn của các nguồn lực quanh ta, các nguồn lực có ảnh hưởng lên vạn vật.
- EN: It will be well over a trillion dollars by 2050.
  VI: và trước năm 2050, nó sẽ tăng lên hơn một nghìn tỷ dollar.
- EN: They simply want to do whatever they've done before.
  VI: Họ đơn giản chỉ muốn làm cái mà họ đã làm được trước đó.
- EN: But at the time that puberty begins, that means between about age 10 to 12 in girls, 12 to 14 in boys, with breast budding or two to three times increase in the gonads in the case of genetic males, by that particular point, the child who says they are in the absolute wrong body is almost certain to be transgender and is extremely unlikely to change those feelings, no matter how anybody tries reparative therapy or any other noxious things.
  VI: Lúc tuổi dậy thì bắt đầu, với các em gái, tức là từ 10 đến 12 tuổi, các em trai là từ 12 đến 14 tuổi, khi vú bắt đầu nhú lên, hoặc cơ quan sinh dục to lên từ hai đến ba lần ở các em nam, vào thời điểm đặc biệt đó, nếu đứa trẻ nói rằng cơ thể của nó không đúng như phải có thì hầu như chắc chắn đó là đứa trẻ chuyển giới và cực kỳ khó cho nó thay đổi cảm giác đó, bất luận người ngoài có cố dùng liệu pháp thay đổi gì đi nữa hoặc bất cứ cách xấu xa độc hại gì khác.
- EN: Finally, in desperation, they went and they consulted a wise old woman.
  VI: Cuối cùng, không biết phải làm sao, họ đến gặp và hỏi ý kiến một bà lão thông thái.

**phomt_train_500k**

- EN: Apply glyphosate herbicide to the leaves, stalks, and shoots of the bamboo.
  VI: Phun thuốc diệt cỏ glyphosate lên lá, cành và măng tre.
- EN: This will open a window with customization options in another drop - down menu.
  VI: Một cửa sổ khác sẽ mở ra với các tuỳ chọn nằm trong trình đơn thả xuống.
- EN: - Let's cut him off.
  VI: - Cắt nó đi.
- EN: Let's go find him.
  VI: - Đi tìm hắn đi
- EN: (Laughter) That is how innovation happens.
  VI: (Tiếng cười) Đó là cách mà những sáng kiến xuất hiện.
- EN: There's no guarantee I can find the cure again.
  VI: Không có gì bảo đảm chúng ta sẽ tìm ra cách chữa trị lần nữa.

![Độ dài và tỉ lệ độ dài](step0_lengths.png)
