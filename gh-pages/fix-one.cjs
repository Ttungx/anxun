const fs = require('fs');
const path = require('path');

const srcFile = path.join(__dirname, 'src/content/ji-shu-shen-ru/ji-shu-zu-jian/fu-he-yun-xing-shi.mdx');
let c = fs.readFileSync(srcFile, 'utf-8');

// Fix MDX syntax issues
c = c.replace(/<(\d)/g, '&lt;$1');
c = c.replace(/```mermaid/g, '```text');

// Extract title
const lines = c.split('\n');
let title = '复核运行时：Legacy 与 LangGraph';
for (const l of lines) {
  const t = l.trim();
  if (t && !t.startsWith('#') && !t.startsWith('```') && !t.startsWith('|') && !t.startsWith('Sources')) {
    title = t.slice(0, 80);
    break;
  }
}

// Add frontmatter
c = `---\ntitle: "${title}"\n---\n\n${c}`;
fs.writeFileSync(srcFile, c);
console.log('Done');
