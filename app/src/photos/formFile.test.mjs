// Expo 58 fetch의 FormData 변환이 사진 파일을 받는지 확인해요. expo 빌드 파일이 확장자 없이 import해서 로더가 필요해요.
//   node --import ./scripts/resolve-js.mjs --test src/photos/formFile.test.mjs
import assert from 'node:assert/strict';
import test from 'node:test';
import { convertFormDataAsync } from '../../node_modules/expo/build/winter/fetch/convertFormData.js';
import { formFile } from './formFile.js';

// 휴대폰의 FormData(React Native + Expo 패치)는 넣은 값을 그대로 들고 있어요. 변환은 entries()만 써요.
class PhoneFormData {
  constructor() {
    this.parts = [];
  }
  append(name, value) {
    this.parts.push([name, value]);
  }
  entries() {
    return this.parts;
  }
}

class FakeFile {
  bytes() {
    return Promise.resolve(new Uint8Array([0xff, 0xd8, 0xff]));
  }
}

test('Expo fetch가 formFile로 넣은 사진을 멀티파트로 바꿔요', async () => {
  const form = new PhoneFormData();
  form.append('client_photo_id', 'asset-1');
  form.append('file', formFile(new FakeFile(), 'photo.jpg', 'image/jpeg'));
  const { body } = await convertFormDataAsync(form, 'B');
  const text = Buffer.from(body).toString('latin1');
  assert.match(text, /name="file"; filename="photo\.jpg"\r\ncontent-type: image\/jpeg\r\n\r\n\xff\xd8\xff\r\n/);
  assert.match(text, /name="client_photo_id"\r\n\r\nasset-1\r\n/);
});

test('예전 방식 { uri }는 Expo fetch가 받지 않아요', async () => {
  const form = new PhoneFormData();
  form.append('file', { uri: 'file:///tmp/a.jpg', name: 'a.jpg', type: 'image/jpeg' });
  await assert.rejects(convertFormDataAsync(form, 'B'), /Unsupported FormDataPart implementation/);
});
