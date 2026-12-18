-- Neovim settings, no plugins yet. Lives in ~/.config/nvim.
vim.g.mapleader = " "

local o = vim.opt
o.number = true
o.relativenumber = true
o.mouse = "a"
o.expandtab = true
o.shiftwidth = 4
o.tabstop = 4
o.smartindent = true
o.ignorecase = true
o.smartcase = true
o.undofile = true
o.splitright = true
o.splitbelow = true
o.scrolloff = 5
o.signcolumn = "yes"
o.termguicolors = true
o.list = true
o.listchars = { tab = "» ", trail = "·", nbsp = "␣" }

-- Esc clears search highlights; leader+y copies to the system clipboard.
vim.keymap.set("n", "<Esc>", "<cmd>nohlsearch<CR>")
vim.keymap.set({ "n", "v" }, "<leader>y", '"+y')

-- Two-space indent for files that usually use it.
vim.api.nvim_create_autocmd("FileType", {
  pattern = { "lua", "json", "yaml", "javascript", "typescript", "typescriptreact", "html", "css" },
  callback = function() vim.opt_local.shiftwidth = 2; vim.opt_local.tabstop = 2 end,
})
