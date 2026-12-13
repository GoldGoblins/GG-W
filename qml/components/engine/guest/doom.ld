ENTRY(_start)
PHDRS { text PT_LOAD FLAGS(5); data PT_LOAD FLAGS(6); }
SECTIONS
{
  . = 0x1000;
  .text : { KEEP(*(.text.start)) *(.text .text.*) } :text
  .rodata : { *(.rodata .rodata.* .srodata .srodata.*) } :text
  . = ALIGN(16);
  .data : { *(.data .data.* .sdata .sdata.*) } :data
  .bss (NOLOAD) : { __bss_start = .; *(.bss .bss.* .sbss .sbss.* COMMON) __bss_end = .; } :data
  . = ALIGN(16);
  __heap_start = .;
  /DISCARD/ : { *(.comment .note .eh_frame .eh_frame_hdr) }
  ASSERT(__heap_start < 0x00800000, "Doom static state leaves too little heap")
}
