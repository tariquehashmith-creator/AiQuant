import "./style.css"
import Shell from "./operations/shell"
import "./operations/ops.css"
export const metadata = { title: "AI Quant Labs · Operations" }
export default function Layout({children}:{children:React.ReactNode}) {
  return <html lang="en"><body><Shell>{children}</Shell></body></html>
}
