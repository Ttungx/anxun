const fs = require('fs');
const path = require('path');

const srcDir = '/root/anxun/.zread/wiki/versions/2026-06-18-232304';
const destDir = '/root/anxun/gh-pages/src/content';

const slugs = {
  'xiang-mu-gai-shu-yu-he-xin-jie-zhi': 'xiang-mu-gai-shu',
  'huan-jing-zhun-bei-yu-jian-qi-dong': 'huan-jing-zhun-bei',
  'kai-fa-mo-shi-yu-re-geng-xin-pei-zhi': 'kai-fa-mo-shi',
  'duo-bian-yuan-jie-dian-lian-diao-pei-zhi': 'duo-jie-dian-lian-diao',
  'san-ceng-ping-mian-yu-luo-ji-tuo-bu': 'san-ceng-ping-mian',
  'duan-yun-tong-xin-bian-jie-yu-qi-yue-yue-shu': 'duan-yun-tong-xin',
  'shuang-ceng-agent-xun-huan-jia-gou': 'shuang-ceng-agent',
  'bian-yuan-wu-jie-duan-jian-ce-liu-shui-xian': 'wu-jie-duan-jian-ce',
  'zhong-xin-ce-fu-he-yu-diao-cha-bi-huan': 'zhong-xin-fu-he',
  'liu-liang-fen-ci-yu-shuang-zhong-jie-duan-ji-zhi': 'liu-liang-fen-ci',
  'svm-guo-lu-yu-llm-tui-li-fu-wu': 'svm-llm',
  'fu-he-yun-xing-shi-legacy-yu-langgraph': 'fu-he-yun-xing-shi',
  'hu-lan-ce-lue-yu-qu-zheng-huan-cun-ji-zhi': 'hu-lan-ce-lue',
  'react-qian-duan-jia-gou-yu-zhuang-tai-guan-li': 'react-qian-duan',
  'fastapi-hou-duan-yu-dai-li-ceng-she-ji': 'fastapi-hou-duan',
  'jian-ce-ren-wu-yu-zhuang-tai-cha-xun-jie-kou': 'jian-ce-ren-wu',
  'an-jian-bian-yuan-yu-guan-lian-fen-xi-jie-kou': 'an-jian-bian-yuan',
  'xie-tong-tai-shi-wen-da-yu-zhong-xin-fen-xi-jie-kou': 'xie-tong-tai-shi',
  'docker-compose-yu-yun-xing-shi-pei-zhi': 'docker-compose',
  'jian-kang-jian-cha-zhi-biao-yu-ri-zhi-gui-fan': 'jian-kang-jian-cha',
  'sqlite-cun-chu-yu-bao-gao-gui-dang-ji-zhi': 'sqlite-cun-chu',
  'ce-shi-tao-jian-yu-qi-yue-yan-zheng-kuang-jia': 'ce-shi-tao-jian',
  'ji-zhu-zhai-wu-zhui-zong-yu-zhi-xing-ji-hua': 'ji-shu-zhai-wu',
};

const dirs = {
  'xiang-mu-gai-shu': ['kuai-su-ru-men', null],
  'huan-jing-zhun-bei': ['kuai-su-ru-men', null],
  'kai-fa-mo-shi': ['kuai-su-ru-men', null],
  'duo-jie-dian-lian-diao': ['kuai-su-ru-men', null],
  'san-ceng-ping-mian': ['ji-shu-shen-ru', 'jia-gou-she-ji'],
  'duan-yun-tong-xin': ['ji-shu-shen-ru', 'jia-gou-she-ji'],
  'shuang-ceng-agent': ['ji-shu-shen-ru', 'jia-gou-she-ji'],
  'wu-jie-duan-jian-ce': ['ji-shu-shen-ru', 'he-xin-gong-zuo-liu'],
  'zhong-xin-fu-he': ['ji-shu-shen-ru', 'he-xin-gong-zuo-liu'],
  'liu-liang-fen-ci': ['ji-shu-shen-ru', 'ji-shu-zu-jian'],
  'svm-llm': ['ji-shu-shen-ru', 'ji-shu-zu-jian'],
  'fu-he-yun-xing-shi': ['ji-shu-shen-ru', 'ji-shu-zu-jian'],
  'hu-lan-ce-lue': ['ji-shu-shen-ru', 'ji-shu-zu-jian'],
  'react-qian-duan': ['ji-shu-shen-ru', 'kong-zhi-tai-ying-yong'],
  'fastapi-hou-duan': ['ji-shu-shen-ru', 'kong-zhi-tai-ying-yong'],
  'jian-ce-ren-wu': ['ji-shu-shen-ru', 'api-gui-fan'],
  'an-jian-bian-yuan': ['ji-shu-shen-ru', 'api-gui-fan'],
  'xie-tong-tai-shi': ['ji-shu-shen-ru', 'api-gui-fan'],
  'docker-compose': ['ji-shu-shen-ru', 'ji-chu-she-shi'],
  'jian-kang-jian-cha': ['ji-shu-shen-ru', 'ji-chu-she-shi'],
  'sqlite-cun-chu': ['ji-shu-shen-ru', 'ji-chu-she-shi'],
  'ce-shi-tao-jian': ['ji-shu-shen-ru', 'gong-cheng-shi-jian'],
  'ji-shu-zhai-wu': ['ji-shu-shen-ru', 'gong-cheng-shi-jian'],
};

const REPO = 'https://github.com/Ttungx/tanwei/blob/main';

// Build reverse mapping: numbered-filename -> full URL path
const linkMap = {};
const files0 = fs.readdirSync(srcDir).filter(f => f.endsWith('.md'));
files0.forEach(f => {
  const numbered = f.replace('.md', '');
  const key = numbered.replace(/^\d+-/, '');
  const slug = slugs[key];
  if (!slug || !dirs[slug]) return;
  const [sec, grp] = dirs[slug];
  linkMap[numbered] = '/' + sec + (grp ? '/' + grp : '') + '/' + slug;
});
console.log('Link map:', Object.keys(linkMap).length, 'entries');

// Ensure directories
fs.mkdirSync(destDir, { recursive: true });
const allDirs = new Set(['kuai-su-ru-men', 'ji-shu-shen-ru']);
Object.values(dirs).forEach(([sec, grp]) => {
  allDirs.add(sec);
  if (grp) allDirs.add(sec + '/' + grp);
});
allDirs.forEach(d => fs.mkdirSync(path.join(destDir, d), { recursive: true }));

// Process each file
const files = fs.readdirSync(srcDir).filter(f => f.endsWith('.md'));
files.forEach(f => {
  const key = f.replace(/^\d+-/, '').replace('.md', '');
  const slug = slugs[key];
  if (!slug || !dirs[slug]) { console.log('SKIP:', f); return; }

  let content = fs.readFileSync(path.join(srcDir, f), 'utf-8');

  // 1. Title
  let title = slug.replace(/-/g, ' ');
  const firstPara = content.split('\n').find(l => {
    const t = l.trim();
    return t && !t.startsWith('#') && !t.startsWith('```') && !t.startsWith('|') && !t.startsWith('Sources');
  });
  if (firstPara) {
    title = firstPara.trim().split(/[。？！\n]/)[0].slice(0, 100);
    title = title.replace(/[""\u201c\u201d]/g, "'");
  }

  // 2. Sources -> GitHub links
  content = content.replace(/^Sources: (.+)$/gm, (_, refs) => {
    return '> \u{1F4CE} \u53C2\u8003\uFF1A' + refs.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (_, text, url) => {
      return '[' + text + '](' + REPO + '/' + url + ')';
    });
  });

  // 3. Rewrite internal links: (NUMBER-slug-text) -> (/section/group/slug)
  content = content.replace(/\]\((\d+-[a-z0-9-]+)\)/g, (match, numbered) => {
    if (linkMap[numbered]) return '](' + linkMap[numbered] + ')';
    return match;
  });

  // 4. MDX syntax fixes
  content = content.replace(/<(\d)/g, '&lt;$1');
  content = content.replace(/\$\{([^}]*)\}/g, '&#36;&#123;$1&#125;');
  content = content.replace(/```mermaid/g, '```text');

  // Fix braces in inline code (not fenced blocks)
  const fencedBlocks = [];
  content = content.replace(/```[\s\S]*?```/g, (match) => {
    fencedBlocks.push(match);
    return '\x00FENCED' + (fencedBlocks.length - 1) + '\x00';
  });
  content = content.replace(/`([^`]*)`/g, (match, inner) => {
    return '`' + inner.replace(/\{/g, '&#123;').replace(/\}/g, '&#125;') + '`';
  });
  content = content.replace(/\x00FENCED(\d+)\x00/g, (_, idx) => fencedBlocks[parseInt(idx)]);

  // Remove << >>
  content = content.replace(/<</g, '').replace(/>>/g, '');

  // 5. Add frontmatter
  content = '---\ntitle: "' + title + '"\n---\n\n' + content;

  // 6. Write
  const [sec, grp] = dirs[slug];
  const destPath = path.join(destDir, sec, grp || '', slug + '.mdx');
  fs.writeFileSync(destPath, content, 'utf-8');
  console.log('OK:', slug);
});

console.log('\nDone! ' + files.length + ' files processed');
