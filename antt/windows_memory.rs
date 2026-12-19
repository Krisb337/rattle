// Windows charges commitment for writable mappings. Reserve the full arena
// once, then commit prefixes without replacing any existing mappings.
#[cfg(windows)]
mod win {
    #[link(name = "kernel32")]
    unsafe extern "system" {
        fn VirtualAlloc(at: *mut u8, size: usize, flags: u32, protect: u32) -> *mut u8;
        fn VirtualFree(base: *mut u8, size: usize, flags: u32) -> i32;
    }

    const RESERVE: u32 = 0x2000;
    const COMMIT: u32 = 0x1000;
    const RELEASE: u32 = 0x8000;
    const READ_WRITE: u32 = 4;

    pub(super) fn map(at: usize, bytes: usize) -> Option<*mut u8> {
        let flags = if at == 0 { RESERVE | COMMIT } else { COMMIT };
        // SAFETY: nonzero addresses only extend an arena within its reserved capacity.
        let p = unsafe { VirtualAlloc(std::ptr::without_provenance_mut(at), bytes, flags, READ_WRITE) };
        (!p.is_null()).then_some(p)
    }

    pub(super) fn map_few(bytes: usize, capacity: usize) -> Option<*mut u8> {
        if bytes > capacity { return None; }
        // SAFETY: the OS selects an unused region.
        let p = unsafe { VirtualAlloc(std::ptr::null_mut(), capacity, RESERVE, READ_WRITE) };
        if p.is_null() { return None; }
        if map(p.addr(), bytes).is_none() {
            // SAFETY: this reservation has never escaped.
            unsafe { unmap(p, capacity) };
            return None;
        }
        Some(p)
    }

    pub(super) unsafe fn unmap(base: *mut u8, _: usize) {
        // SAFETY: called exactly once at the original reservation base.
        unsafe { VirtualFree(base, 0, RELEASE) };
    }
}

#[cfg(windows)]
use win::{map, map_few, unmap};
#[cfg(not(windows))]
use libc::munmap as unmap;

#[cfg(windows)]
pub fn address_space() -> usize {
    // x64 user address space. Use incremental commitment independently of this limit.
    usize::try_from(1u64 << 47).unwrap_or(usize::MAX)
}

#[cfg(windows)]
pub fn commit(_: &[Cell<u64>]) {}

#[cfg(windows)]
pub fn release(words: &[Cell<u64>]) {
    words.iter().for_each(|word| word.set(0));
}


// Recycled chunks remain committed. The callers overwrite them before use.
#[cfg(windows)]
fn pages(from: usize, to: usize) -> Range<usize> { from..to }

#[cfg(windows)]
fn give_back<T>(_: *const T, _: Range<usize>) -> bool { false }
