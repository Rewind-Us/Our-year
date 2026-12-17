// FormData에 사진 파일을 넣을 때 써요.
// Expo 58의 fetch는 React Native 방식의 { uri, name, type }을 받지 않아요("Unsupported FormDataPart implementation").
// 그래서 보내기 직전에 파일 내용을 읽는 bytes()를 가진 객체로 넣어요. name과 type은 그대로 멀티파트 헤더가 돼요.
export function formFile(file, name, type) {
  return { name, type, bytes: () => file.bytes() };
}
