export default {
  output: "standalone",
  poweredByHeader: false,
  async headers() {
    return [{ source: "/:path*", headers: [{key:"X-Frame-Options", value:"DENY"}] }]
  }
}
