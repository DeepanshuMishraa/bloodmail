#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <ImageIO/ImageIO.h>
#include "photo.h"

uint8_t *bm_decode_apple(SLICE(data), unsigned *w, unsigned *h, bool reader) {
    @autoreleasepool {
        NSData *bytes = [NSData dataWithBytesNoCopy:(void *)data length:data_len freeWhenDone:NO];
        NSDictionary *options = @{(__bridge NSString *)kCGImageSourceShouldCache: @NO};
        CGImageSourceRef source = CGImageSourceCreateWithData((__bridge CFDataRef)bytes,
                                                               (__bridge CFDictionaryRef)options);
        if (!source) return NULL;
        NSDictionary *info = CFBridgingRelease(CGImageSourceCopyPropertiesAtIndex(source, 0, NULL));
        NSInteger width = [info[(__bridge NSString *)kCGImagePropertyPixelWidth] integerValue];
        NSInteger height = [info[(__bridge NSString *)kCGImagePropertyPixelHeight] integerValue];
        if (width <= 0 || height <= 0 || width > 8192 || height > 8192 ||
            !bm_valid_dimensions((unsigned)width, (unsigned)height, reader, data[0] == 0xff)) {
            CFRelease(source);
            return NULL;
        }
        NSDictionary *crop = @{(__bridge NSString *)kCGImageSourceCreateThumbnailFromImageAlways: @YES,
                               (__bridge NSString *)kCGImageSourceCreateThumbnailWithTransform: @YES,
                               (__bridge NSString *)kCGImageSourceThumbnailMaxPixelSize: @(reader ? BM_IMAGE_EDGE : BM_FACE_LIMIT)};
        CGImageRef image = CGImageSourceCreateThumbnailAtIndex(source, 0, (__bridge CFDictionaryRef)crop);
        CFRelease(source);
        if (!image) return NULL;
        *w = (unsigned)CGImageGetWidth(image);
        *h = (unsigned)CGImageGetHeight(image);
        if (!bm_valid_dimensions(*w, *h, reader, false)) { CGImageRelease(image); return NULL; }
        uint8_t *pixels = calloc((size_t)*w * *h, 4);
        CGColorSpaceRef space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        CGContextRef context = pixels && space ?
            CGBitmapContextCreate(pixels, *w, *h, 8, *w * 4, space,
                                  kCGBitmapByteOrder32Little | kCGImageAlphaPremultipliedFirst) : NULL;
        if (space) CGColorSpaceRelease(space);
        if (context) {
            CGContextDrawImage(context, CGRectMake(0, 0, *w, *h), image);
            CGContextRelease(context);
        } else { free(pixels); pixels = NULL; }
        CGImageRelease(image);
        return pixels;
    }
}
