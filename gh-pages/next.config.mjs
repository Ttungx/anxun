import nextra from 'nextra'

const withNextra = nextra({})

export default withNextra({
  output: 'export',
  basePath: '/tanwei',
  trailingSlash: true,
  images: { unoptimized: true },
  webpack: (config) => {
    config.resolve.alias['next-mdx-import-source-file'] = [
      'private-next-root-dir/mdx-components',
      'private-next-root-dir/src/mdx-components',
    ]
    return config
  },
})
