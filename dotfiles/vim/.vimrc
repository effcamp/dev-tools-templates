" Plain Vim settings, for boxes without Neovim.
set nocompatible
syntax on
filetype plugin indent on
let mapleader = " "
set number relativenumber
set mouse=a
set expandtab shiftwidth=4 tabstop=4 smartindent
set ignorecase smartcase incsearch hlsearch
set splitright splitbelow
set scrolloff=5
set backspace=indent,eol,start
set laststatus=2 showcmd wildmenu
set list listchars=tab:»\ ,trail:·,nbsp:␣
set undofile
if !isdirectory(expand("~/.vim/undo")) | call mkdir(expand("~/.vim/undo"), "p") | endif
set undodir=~/.vim/undo//
nnoremap <silent> <Esc><Esc> :nohlsearch<CR>
autocmd FileType lua,json,yaml,javascript,typescript,html,css setlocal shiftwidth=2 tabstop=2
