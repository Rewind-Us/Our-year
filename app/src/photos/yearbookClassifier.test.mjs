import {test} from 'node:test';
import assert from 'node:assert/strict';
import {decodeContent, excludeContent} from './yearbookClassifier.js';

test('모니터 기준은 49% 이상이며 다른 제외 유형에는 적용하지 않는다',()=>{
  assert.equal(excludeContent({category:4,confidence:.49}),true);
  assert.equal(excludeContent({category:4,confidence:.48999}),false);
  for (const category of [1,2,3,5,6]) assert.equal(excludeContent({category,confidence:.4}),true);
  assert.equal(excludeContent({category:0,confidence:.4}),false);
});
test('TFLite 확률 7개를 확인하고 최댓값 위치를 사용한다',()=>{
  const result = decodeContent(new Float32Array([.2,.1,.1,.1,.5,0,0]).buffer);
  assert.deepEqual(result,{category:4,confidence:.5});
  for(const x of [[1], [NaN,1,0,0,0,0,0], Array(7).fill(.2)]) {
    assert.throws(()=>decodeContent(new Float32Array(x).buffer));
  }
});
