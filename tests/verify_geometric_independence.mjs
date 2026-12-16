// A falsifiable single-entry edit at the full logical shape. All entries
// below are integer numerators, before the common scale is applied.
import assert from 'node:assert/strict';
import * as F from '../qml/components/engine/RelationCloudFactorizedGeometry.js';

const side=2**22, entries=BigInt(side)**2n;
const tile={row:0,column:0,rows:3,columns:3};
const determinant=([a,b,c,d,e,f,g,h,i])=>a*(e*i-f*h)-b*(d*i-f*g)+c*(d*h-e*g);
function example(rank) {
    let m=F.createMatrix({rows:side,columns:side,rank,cloud:7});
    const values=rank===2 ? Int16Array.of(1,0, 0,1, 1,1) : Int16Array.of(1,0,0, 0,1,0, 1,1,1);
    for (const which of ['left','right'])
        m=F.writeFactorTile(m,undefined,which,{...tile,columns:rank},values);
    return m;
}
const two=example(2), base=F.readTile(two,undefined,tile);
assert.deepEqual([...base],[1,0,1, 0,1,1, 1,1,2]);
assert.equal(determinant(base),0);
const target=base.slice();
target[8]+=1;
assert.equal(determinant(target),1);
// Every 3x3 submatrix of L R^T at rank two has determinant zero. This
// change is therefore impossible even if BOTH factors are freely retrained.
// As a positive control, an extra direction realizes this exact target.
const three=example(3);
assert.deepEqual(F.readTile(three,undefined,tile),target);
assert.equal(F.stats(two).logicalBytes,32*1024**2);
assert.equal(F.stats(three).logicalBytes,48*1024**2);
assert.equal(entries/8n,2n**41n);
assert.equal(entries*2n,2n**45n);
console.log(JSON.stringify({status:'PASS',entries:Number(entries),before:determinant(base),
    target:determinant(target),rank3Matched:true,minimumBinaryBytes:Number(entries/8n),
    minimumIndependentInt16Bytes:Number(entries*2n),availableFactorBytes:F.stats(two).logicalBytes}));
