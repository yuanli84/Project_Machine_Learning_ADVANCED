# Phân tích lỗi theo loại (iwslt_dev, 1553 câu)

Tỉ lệ % câu mắc từng loại lỗi (luật tự động, xem đầu `error_analysis.py`):

| model | so_lieu | ten_rieng | sot_tieng_anh | bo_y | lap_bia | có ít nhất 1 lỗi |
|---|---|---|---|---|---|---|
| E0 | 1.0 | 5.1 | 2.2 | 1.9 | 2.6 | 12.1 |
| E0v | 0.3 | 2.6 | 2.6 | 1.5 | 2.1 | 8.7 |
| E7 | 0.6 | 3.0 | 2.9 | 0.6 | 2.3 | 9.1 |
| N1 | 0.1 | 0.3 | 3.5 | 0.5 | 2.7 | 6.8 |

## so_lieu
- [E0] EN: And she's hitting a 257.
  - máy: Và cô ấy đang ở đường số 25
  - mẫu: Và đạt chỉ số những 257.
- [E0] EN: The typical Walmart today offers you 100,000 products.
  - máy: Những điển hình điển hình ngày nay cho bạn các loại sản phẩm.
  - mẫu: Walmart thời nay đưa cho bạn tới 100.000 sản phẩm
- [E0v] EN: And she's hitting a 257.
  - máy: Và cô ấy đang ở vị trí 277.
  - mẫu: Và đạt chỉ số những 257.
- [E0v] EN: In this country, as many as 24,000 Canadians die of preventable medical errors.
  - máy: Ở đất nước này, có tới 250,000 người Canada chết vì những sai lầm y tế có thể phòng ngừa được.
  - mẫu: Trong đất nước này, tới 24000 người dân Canada qua đời vì những sai sót y học có thể phòng tránh được.
- [E7] EN: She was born in the 1880's and the experience of slavery very much shaped the way she saw the world.
  - máy: Bà được sinh ra vào những năm 1890 và trải nghiệm của chế độ nô lệ rất hình thành cách bà nhìn nhận thế giới.
  - mẫu: và bà sinh vào những năm 1880 và phải niếm trải những tháng ngày làm nô lệ, chính điều đó đã định hình nên cách bà nhìn nhận cuộc đời.
- [E7] EN: But the ninth largest retailer, the ninth biggest retailer in the world today is Aldi, and it offers you only 1,400 products -- one kind of canned tomato sauce.
  - máy: Nhưng nhà bán lẻ lớn thứ chín, nhà bán lẻ lớn thứ chín trên thế giới ngày nay là Aldi, và nó chỉ cung cấp cho bạn  sản phẩm -- một loại nước sốt cà chua đóng hộp.
  - mẫu: Nhưng cửa hảng bán lẻ lớn thứ 9 cửa hàng bán lẻ đứng thứ 9 trên thế giới hiện nay là Aldi Và nó chỉ đưa ra 1400 sản phẩm 1 loại sốt cà được đóng hộp
- [N1] EN: Today, there are 2.3 million.
  - máy: Ngày nay, có 2,3 triệu người.
  - mẫu: Ngày nay, con số đó đã lên đến 2,3 triệu
- [N1] EN: The U.S. Secret Service, two months ago, froze the Swiss bank account of Mr. Sam Jain right here, and that bank account had 14.9 million U.S. dollars on it when it was frozen.
  - máy: Dịch vụ bí mật Mỹ, hai tháng trước, đã đóng băng tài khoản ngân hàng Thụy Sĩ của ông Sam Jain ngay đây, và tài khoản ngân hàng đó có 14,9 triệu đô la Mỹ trên đó khi nó bị đóng băng.
  - mẫu: Cơ quan mật vụ Hoa Kỳ, 2 tháng trước đã đóng băng tài khoản ngân hàng Thuỵ Sỹ của Sam Jain, người trong ảnh với 14.9 triệu đô la trong tài khoản tại thời điểm bị đóng băng.

## ten_rieng
- [E0] EN: This is Bjorn Sundin.
  - máy: Đây là dung mạo.
  - mẫu: Bjorn Sundin.
- [E0] EN: So that's OccupytheSEC movement has done.
  - máy: Vì vậy, đó là OFOF bảo dưỡng sơ bộ chuyển động đã thực hiện.
  - mẫu: Đó chính là những gì OccupytheSEC đã làm.
- [E0v] EN: So that worked. So booya for Scott.
  - máy: Vậy là thành công rồi.
  - mẫu: Và điều đó đã đúng. Một tràng vỗ tay cho Scott.
- [E0v] EN: It has an app, a Web and mobile app, called Citizens Connect.
  - máy: Nó có một ứng dụng, một trang web và ứng dụng di động, được gọi là Công dân Kết nối.
  - mẫu: Nó còn có 1 ứng dụng, 1 website và 1 ứng dụng trên điện thoại, mang tên Citizens Connect.
- [E7] EN: It has an app, a Web and mobile app, called Citizens Connect.
  - máy: Nó có một ứng dụng, một ứng dụng Web và di động, được gọi là Công dân kết nối.
  - mẫu: Nó còn có 1 ứng dụng, 1 website và 1 ứng dụng trên điện thoại, mang tên Citizens Connect.
- [E7] EN: Here you see, with felt and paper water bottles, we have Geordie making...
  - máy: Các bạn thấy đấy, với những chai nước có cảm giác và giấy, chúng tôi có sản phẩm sản xuấte
  - mẫu: Và ở đây bạn sẽ thấy, cùng với vải nỉ, giấy và chai nước, Geordie đã làm ra...
- [N1] EN: And one time I was over there listening to these women talk, and after a couple of hours Ms. Parks turned to me and she said, "Now Bryan, tell me what the Equal Justice Initiative is.
  - máy: Và một lần tôi ở đó nghe những người phụ nữ nói chuyện, và sau một vài giờ, bà Parks quay lại với tôi và nói, "Brian, hãy nói với tôi sáng kiến công lý bình đẳng là gì.
  - mẫu: có một lần tôi đến và nghe họ nói sau vài tiếng, bà Park quay sang và nói: "Nào, Bryan, hãy nói cho tôi nghe về đơn kiến nghị tính công bằng của tư pháp
- [N1] EN: The program is called Code for America, and it's a little bit like a Peace Corps for geeks.
  - máy: Chương trình được gọi là Code for America, và nó giống như một Quân đoàn hoà bình cho những kẻ ngốc.
  - mẫu: Chương trình này được gọi là Code for America và chương trình này khá giống Peace Corps cho dân nghiền máy tính.

## sot_tieng_anh
- [E0] EN: And then, so if you can just turn on the slide that's on.
  - máy: Và sau đó, nếu bạn chỉ cần bật slide đó lên.
  - mẫu: Tiếp theo, nếu bạn có thể bật trang báo cáo này lên.
- [E0] EN: If I had really been a egotist, I would have put it into a virus and released it in the room.
  - máy: Nếu tôi thực sự là một kẻ ích kỷ, tôi đã đưa nó vào một virus và giải phóng nó trong phòng.
  - mẫu: Nếu như tôi là một kẻ tự tôn tự phụ, tôi có thể đã biến nó thành một loại vi-rút và thả nó vào căn phòng này.
- [E0v] EN: Except they can if they hack into a foreign C.A.
  - máy: Ngoại trừ họ có thể nếu họ hack vào CIA nước ngoài.
  - mẫu: Nhưng mọi thứ sẽ khác, nếu chính phủ có thể tấn công vào các đơn vị cung cấp chứng chỉ bảo mật
- [E0v] EN: So how do people die as the result of a hack like this?
  - máy: Vậy làm thế nào để người ta chết vì một vụ hack như thế này?
  - mẫu: Làm thế nào mà việc tấn công này có thể khiến ai đó mất mạng được?
- [E7] EN: Except they can if they hack into a foreign C.A.
  - máy: Ngoại trừ việc họ có thể, nếu họ hack vào một C.A nước ngoài.
  - mẫu: Nhưng mọi thứ sẽ khác, nếu chính phủ có thể tấn công vào các đơn vị cung cấp chứng chỉ bảo mật
- [E7] EN: So how do people die as the result of a hack like this?
  - máy: Vậy làm thế nào để người ta chết như là kết quả của một vụ hack như thế này?
  - mẫu: Làm thế nào mà việc tấn công này có thể khiến ai đó mất mạng được?
- [N1] EN: Except they can if they hack into a foreign C.A.
  - máy: Trừ khi họ có thể nếu họ hack vào một C.A. nước ngoài.
  - mẫu: Nhưng mọi thứ sẽ khác, nếu chính phủ có thể tấn công vào các đơn vị cung cấp chứng chỉ bảo mật
- [N1] EN: And there were rare but searing chants of "slit-eye" and the occasional graffiti: "Asian, go home."
  - máy: Và có những bài hát hiếm có nhưng nóng bỏng về "slit-eye" và đôi khi những bức vẽ: "Asian, go home."
  - mẫu: Thỉnh thoảng, dù ít, tôi nghe thấy tràng chế giễu xé lòng "đồ mắt hí" và thỉnh thoảng có hình vẽ trên tường: "Lũ châu Á, cút về nhà."

## bo_y
- [E0] EN: They had been pushed genetically.
  - máy: Họ đã được thực hiện.
  - mẫu: Đã có một sự tác động về gen lên trên loại cá này
- [E0] EN: So this is great. This is the digital meeting the physical.
  - máy: Đây là cuộc gặp gỡ vật lý.
  - mẫu: Điều này thật thú vị. Đây chính là cách công nghệ tiếp cận với đời sống thực.
- [E0v] EN: So that worked. So booya for Scott.
  - máy: Vậy là thành công rồi.
  - mẫu: Và điều đó đã đúng. Một tràng vỗ tay cho Scott.
- [E0v] EN: My cousins would be running around everywhere.
  - máy: Em họ tôi sẽ chạy khắp nơi.
  - mẫu: Các anh chị em họ của tôi cứ xung quanh bà mọi nơi
- [E7] EN: My cousins would be running around everywhere.
  - máy: Em họ tôi chạy khắp nơi.
  - mẫu: Các anh chị em họ của tôi cứ xung quanh bà mọi nơi
- [E7] EN: She was tough, she was strong, she was powerful.
  - máy: Cô ấy mạnh mẽ, mạnh mẽ, mạnh mẽ.
  - mẫu: Bà rất cứng rắn, mạnh mẽ và đầy quyền lực trong gia đình
- [N1] EN: Except they can if they hack into a foreign C.A.
  - máy: Trừ khi họ có thể nếu họ hack vào một C.A. nước ngoài.
  - mẫu: Nhưng mọi thứ sẽ khác, nếu chính phủ có thể tấn công vào các đơn vị cung cấp chứng chỉ bảo mật
- [N1] EN: Well this is a really extraordinary honor for me.
  - máy: Đây là một vinh dự phi thường đối với tôi.
  - mẫu: Thật là vinh hạnh cho tôi khi được đứng đây và cùng chia sẻ với mọi người

## lap_bia
- [E0] EN: They had to worry about being bombed.
  - máy: Họ phải lo lắng về việc được trả lương.
  - mẫu: họ lo sợ bị ném bom
- [E0] EN: Wooo!
  - máy: Vì vậy, những gì như thế nào!
  - mẫu: Wooo!
- [E0v] EN: They had to worry about being bombed.
  - máy: Họ phải lo lắng về việc bị đánh bom.
  - mẫu: họ lo sợ bị ném bom
- [E0v] EN: It's called batting average.
  - máy: Nó được gọi là đánh bóng trung bình.
  - mẫu: Đó là chỉ số đập bóng.
- [E7] EN: Oh, that's all my time?
  - máy: Oh, đó là tất cả thời gian của tôi à?
  - mẫu: Ồ, tôi hết giờ rồi sao?
- [E7] EN: They had to worry about being bombed.
  - máy: Họ phải lo lắng về việc bị đánh bom.
  - mẫu: họ lo sợ bị ném bom
- [N1] EN: My hunches again.
  - máy: Một lần nữa, cảm giác của tôi.
  - mẫu: Lại là linh cảm.
- [N1] EN: And that means permissionless, it means open, it means generative.
  - máy: Và điều đó có nghĩa là không được phép, nó có nghĩa là mở, nó có nghĩa là tạo ra.
  - mẫu: Điều đó đồng nghĩa với sự không kiểm soát, luôn gợi mở và sản sinh những điều mới.