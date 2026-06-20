const fs = require('fs');
const path = require('path');

function walkDir(dir) {
  fs.readdirSync(dir, { withFileTypes: true }).forEach(entry => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walkDir(full);
    else if (entry.name.endsWith('.mdx')) fixFile(full);
  });
}

function fixFile(fp) {
  let c = fs.readFileSync(fp, 'utf-8');
  const orig = c;

  // Step 1: Extract fenced code blocks to avoid matching inside them
  const codeBlocks = [];
  c = c.replace(/```[\s\S]*?```/g, match => {
    codeBlocks.push(match);
    return `\x00CODEBLOCK${codeBlocks.length - 1}\x00`;
  });

  // Step 2: Replace { and } inside backtick-delimited inline code with HTML entities
  c = c.replace(/`([^`]*)`/g, (match, inner) => {
    const fixed = inner.replace(/\{/g, '&#123;').replace(/\}/g, '&#125;');
    return '`' + fixed + '`';
  });

  // Step 3: Restore fenced code blocks
  c = c.replace(/\x00CODEBLOCK(\d+)\x00/g, (_, idx) => codeBlocks[parseInt(idx)]);

  if (c !== orig) {
    fs.writeFileSync(fp, c, 'utf-8');
    console.log('Fixed: ' + path.basename(fp));
  }
}

walkDir('src/content');
console.log('Done');
