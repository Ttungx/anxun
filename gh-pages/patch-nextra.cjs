// patch-nextra.cjs
// Fix nextra-theme-docs 4.6.1 bug: LayoutPropsSchema requires 'children'
// but Layout component destructures it out before validation.
// See: https://github.com/shuding/nextra/issues (Zod validation bug)
const fs = require('fs');
const path = require('path');

const schemaPath = path.join(__dirname, 'node_modules/nextra-theme-docs/dist/schemas.js');
if (fs.existsSync(schemaPath)) {
  let content = fs.readFileSync(schemaPath, 'utf8');
  const patched = content.replace(
    'children: reactNode,',
    'children: reactNode.optional(),'
  );
  if (patched !== content) {
    fs.writeFileSync(schemaPath, patched);
    console.log('[patch-nextra] Applied: LayoutPropsSchema.children → optional');
  } else {
    console.log('[patch-nextra] Already patched or pattern not found');
  }
}
