// Print a SerialBridge request for a lamp at short address 0.
package main

import (
	"fmt"
	dali "github.com/ArchimedesCrypto/opendali/go"
	"log"
)

func main() {
	f, err := (dali.Target{Kind: dali.Short, Index: 0}).Level(160)
	if err != nil {
		log.Fatal(err)
	}
	request, err := f.Request(false)
	if err != nil {
		log.Fatal(err)
	}
	fmt.Print(request)
}
