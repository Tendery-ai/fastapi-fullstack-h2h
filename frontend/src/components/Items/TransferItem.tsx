import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { UserRoundPen } from "lucide-react"
import { useState } from "react"

import { type ItemPublic, ItemsService, UsersService } from "@/client"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { DropdownMenuItem } from "@/components/ui/dropdown-menu"
import { Label } from "@/components/ui/label"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

interface TransferItemProps {
  item: ItemPublic
  onSuccess: () => void
}

const TransferItem = ({ item, onSuccess }: TransferItemProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const [ownerId, setOwnerId] = useState<string>("")
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const { data: users, isLoading } = useQuery({
    queryKey: ["users", "transfer-targets"],
    queryFn: () => UsersService.readUsers({ skip: 0, limit: 1000 }),
    enabled: isOpen,
  })
  const currentOwner = users?.data.find((u) => u.id === item.owner_id)
  const targets =
    users?.data.filter((u) => u.is_active && u.id !== item.owner_id) ?? []

  const mutation = useMutation({
    mutationFn: () =>
      ItemsService.transferItem({
        id: item.id,
        requestBody: { owner_id: ownerId },
      }),
    onSuccess: () => {
      showSuccessToast("Item transferred successfully")
      setIsOpen(false)
      setOwnerId("")
      onSuccess()
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["items"] })
    },
  })

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DropdownMenuItem
        onSelect={(e) => e.preventDefault()}
        onClick={() => setIsOpen(true)}
      >
        <UserRoundPen />
        Transfer Item
      </DropdownMenuItem>
      <DialogContent className="sm:max-w-md">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (ownerId) mutation.mutate()
          }}
        >
          <DialogHeader>
            <DialogTitle>Transfer Item</DialogTitle>
            <DialogDescription>
              Move "{item.title}" to another active user. They become its owner;
              the current owner loses access.
              {currentOwner && (
                <>
                  {" "}
                  Current owner: <strong>{currentOwner.email}</strong>.
                </>
              )}
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-2 py-4">
            <Label htmlFor={`transfer-owner-${item.id}`}>New owner</Label>
            <Select value={ownerId} onValueChange={setOwnerId}>
              <SelectTrigger
                id={`transfer-owner-${item.id}`}
                className="w-full"
                disabled={isLoading}
              >
                <SelectValue
                  placeholder={isLoading ? "Loading users..." : "Select a user"}
                />
              </SelectTrigger>
              <SelectContent>
                {targets.map((u) => (
                  <SelectItem key={u.id} value={u.id}>
                    {u.full_name ? `${u.full_name} (${u.email})` : u.email}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline" disabled={mutation.isPending}>
                Cancel
              </Button>
            </DialogClose>
            <LoadingButton
              type="submit"
              disabled={!ownerId}
              loading={mutation.isPending}
            >
              Transfer
            </LoadingButton>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export default TransferItem
