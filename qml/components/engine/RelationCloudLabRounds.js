// A round contains one exercise from each of the six existing domains.
// Only its ordinal is retained. The TRAIN and quiz pools remain separate.
const labels=['Räkning','Logik','Tillstånd','Vetenskap','Geometri','Språk'];
const ceiling=10n**19n;
const fmt=n=>n.toLocaleString('sv-SE');
export function labRounds(book){
    const groups=['arithmetic','logic','state','science','geometry','language'];
    const axes=groups.map(group=>book.domains.flatMap((id,k)=>group===id?[k]:[]));
    const sizes=axes.map(ids=>ids.reduce((sum,k)=>sum+BigInt(book.train[k].length),0n));
    const capacity=sizes.reduce((a,b)=>a*b,1n),count=capacity<ceiling?capacity:ceiling;
    function round(id){
        if(typeof id!=='bigint'||id<0n||id>=count)throw RangeError('LAB_ROUND_INDEX');
        // Mixed radices. A cyclic shift determined by earlier digits
        // spreads adjacent rounds across every axis without aliasing.
        let shift=0n;
        return axes.map((ids,g)=>{
            const size=sizes[g],digit=(id%size+shift)%size;
            id/=size;shift=digit*65537n+shift;
            let index=Number(digit);
            for(const k of ids){
                const deck=book.train[k];
                if(index<deck.length)return deck.at(index);
                index-=deck.length;
            }
            throw Error('LAB_ROUND_SOURCE');
        });
    }
    // Rotate sources within each domain for everyday practice and tests.
    // Rare sources still get a turn. Very short test decks can repeat.
    function sample(r,test){
        const pools=test?book.quiz:book.train;
        return axes.map(ids=>{
            const deck=pools[ids[r%ids.length]];
            return deck.at(Math.floor(r/ids.length));
        });
    }
    function show(text,expert){
        if(!/^[1-9]\d{0,19}$/.test(text)||BigInt(text)>count)return 'Välj fråga 1–'+fmt(count)+'.';
        return ['Fråga '+text+' · svar / facit',...round(BigInt(text)-1n).map(({input,target},i)=>
            labels[i]+' · '+input.slice(3)+' '+(expert.answer(input)??'—')+' / '+target)].join('\n');
    }
    async function probe(expert,{n=16384,cancel=()=>false,progress=()=>{}}={}){
        if(!Number.isSafeInteger(n)||n<1||n>1000000)throw RangeError('LAB_ROUND_LIMIT');
        const both=groups.map(()=>new Uint32Array(groups.length));
        let all=0,time=performance.now();
        for(let r=0;r<n;r++){
            if(!(r%128)){
                if(cancel())throw Error('LAB_CANCELLED');
                if(performance.now()-time>7){
                    progress(r,n);await new Promise(resolve=>setTimeout(resolve,0));time=performance.now();
                    if(cancel())throw Error('LAB_CANCELLED');
                }
            }
            const correct=sample(r,true).map(row=>expert.answer(row.input)===row.target);
            if(correct.every(Boolean))all++;
            for(let i=0;i<6;i++)if(correct[i])for(let j=0;j<6;j++)if(correct[j])both[i][j]++;
        }
        const report=['Numeriska regler · alla sex rätt i '+fmt(all)+'/'+fmt(n)+' provomgångar',
            'Båda rätt per par · samma kolumnordning som raderna',
            ...both.map((row,i)=>labels[i]+' · '+Array.from(row,fmt).join(' / ')),
            'Korta provserier återanvänds. Samtidigt rätt mäter inte orsak eller kunskapsöverföring.'].join('\n');
        return {both,all,n,report};
    }
    return {count,round,show,probe,sample};
}
