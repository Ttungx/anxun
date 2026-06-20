const fs = require('fs');
const path = require('path');

const srcDir = '/root/anxun/.zread/wiki/versions/2026-06-18-232304';
const destDir = '/root/anxun/gh-pages/src/content';

// 文件映射：原始文件名（去掉数字前缀）→ 简化 slug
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

// 目录结构：slug → [section, group]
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

// 确保目标目录存在
fs.mkdirSync(destDir, { recursive: true });

// 收集所有需要创建的目录
const allDirs = new Set(['kuai-su-ru-men', 'ji-shu-shen-ru']);
Object.values(dirs).forEach(([sec, grp]) => {
  allDirs.add(sec);
  if (grp) allDirs.add(`${sec}/${grp}`);
});
allDirs.forEach(d => fs.mkdirSync(path.join(destDir, d), { recursive: true }));

// 处理每个文件
const files = fs.readdirSync(srcDir).filter(f => f.endsWith('.md'));
files.forEach(f => {
  // 去掉数字前缀得到 key
  const key = f.replace(/^\d+-/, '').replace('.md', '');
  const slug = slugs[key];
  if (!slug || !dirs[slug]) {
    console.log('SKIP:', f);
    return;
  }

  let content = fs.readFileSync(path.join(srcDir, f), 'utf-8');

  // 1. 提取标题（取第一段正文的第一句，最多 100 字符）
  let title = slug.replace(/-/g, ' ');
  const firstPara = content.split('\n').find(l => {
    const t = l.trim();
    return t && !t.startsWith('#') && !t.startsWith('```') && !t.startsWith('|') && !t.startsWith('Sources');
  });
  if (firstPara) {
    title = firstPara.trim().split(/[。？！\n]/)[0].slice(0, 100);
    // 替换中文引号为单引号避免 YAML 解析冲突
    title = title.replace(/["""]/g, "'");
  }

  // 2. Sources 引用转 GitHub 链接
  content = content.replace(/^Sources: (.+)$/gm, (_, refs) => {
    return '> 📎 参考：' + refs.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (_, text, url) => {
      return `[${text}](${REPO}/${url})`;
    });
  });

  // 3. 修复 MDX 语法冲突
  // <1ms → &lt;1ms
  content = content.replace(/<(\d)/g, '&lt;$1');
  // ${...} 表达式（可能出现在表格或行内）→ &#36;&#123;...&#125;
  content = content.replace(/\$\{([^}]*)\}/g, '&#36;&#123;$1&#125;');
  // Mermaid 代码块 → text（避免 Mermaid 渲染依赖问题）
  content = content.replace(/```mermaid/g, '```text');
  // 行内代码中的 { } → &#123; &#125;（MDX 会将 {} 解析为 JSX 表达式）
  // 先提取 fenced 代码块避免误匹配
  const fencedBlocks = [];
  content = content.replace(/```[\s\S]*?```/g, match => {
    fencedBlocks.push(match);
    return `\x00FENCED${fencedBlocks.length - 1}\x00`;
  });
  content = content.replace(/`([^`]*)`/g, (match, inner) => {
    return '`' + inner.replace(/\{/g, '&#123;').replace(/\}/g, '&#125;') + '`';
  });
  content = content.replace(/\x00FENCED(\d+)\x00/g, (_, idx) => fencedBlocks[parseInt(idx)]);
  // Mermaid UML <<enumeration>> → 去掉 << >>
  content = content.replace(/<</g, '').replace(/>>/g, '');

  // 4. 添加 frontmatter
  content = `---\ntitle: "${title}"\n---\n\n${content}`;

  // 5. 写入目标路径
  const [sec, grp] = dirs[slug];
  const destPath = path.join(destDir, sec, grp || '', `${slug}.mdx`);
  fs.writeFileSync(destPath, content, 'utf-8');
  console.log('OK:', slug);
});

console.log(`\nDone! ${files.length} files processed`);
