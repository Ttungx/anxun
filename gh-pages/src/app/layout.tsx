import { Layout, Navbar } from 'nextra-theme-docs'
import { Head } from 'nextra/components'
import { getPageMap } from 'nextra/page-map'
import 'nextra-theme-docs/style.css'

export const metadata = {
  title: {
    template: '%s – 探微文档',
    default: '探微 – 端云协同安全分析平台',
  },
  description: '探微 (Tanwei) 端云协同安全分析平台技术文档',
}

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const pageMap = await getPageMap()
  return (
    <html lang="zh-CN" suppressHydrationWarning>
      <Head />
      <body>
        <Layout
          navbar={<Navbar logo={<b>探微 Tanwei</b>} />}
          pageMap={pageMap}
          docsRepositoryBase="https://github.com/Ttungx/tanwei"
          feedback={{ content: null }}
          editLink={null}
          sidebar={{ defaultMenuCollapseLevel: 1 }}
          toc={{ title: '本页目录', backToTop: '回到顶部' }}
          themeSwitch={{ dark: '深色模式', light: '浅色模式' }}
          nextThemes={{ defaultTheme: 'dark' }}
          search={null}
        >
          {children}
        </Layout>
      </body>
    </html>
  )
}
