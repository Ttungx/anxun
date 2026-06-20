const fs = require('fs');
const p = '/root/anxun/gh-pages/src/content/ji-shu-shen-ru/ji-shu-zu-jian/fu-he-yun-xing-shi.mdx';
let c = fs.readFileSync(p, 'utf-8');
const before = c;
// Remove all code blocks
c = c.replace(/```[\s\S]*?```/g, '_[code block removed]_');
fs.writeFileSync(p, c);
console.log('Stripped code blocks');
