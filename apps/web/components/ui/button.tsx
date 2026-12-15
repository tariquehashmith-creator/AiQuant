import {Slot} from "@radix-ui/react-slot"
import {twMerge} from "tailwind-merge"
import {clsx} from "clsx"

export function Button({asChild=false,className,...props}:React.ComponentProps<"button"> & {asChild?:boolean}) {
  const Component = asChild ? Slot : "button"
  return <Component className={twMerge(clsx("inline-flex items-center justify-center gap-2 rounded-lg px-4 py-3 font-semibold disabled:opacity-50",className))} {...props}/>
}
